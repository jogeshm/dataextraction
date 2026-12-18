"""REST API for invoice, email, and job-post extraction."""

from __future__ import annotations

import logging
from typing import Annotated, Any, Literal

from fastapi import Body, FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from google.genai import errors as genai_errors
from instructor.core import InstructorRetryException
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from config import get_settings
from extractor import extract_data

logger = logging.getLogger(__name__)

DocumentType = Literal["auto", "email", "invoice", "job_post"]
ResolvedDocumentType = Literal["email", "invoice", "job_post"]

app = FastAPI(
    title="Document Extraction API",
    description=(
        "Extract structured invoice, email, or job-post fields from messy text. "
        "Use document_type='auto' to classify the text before extraction."
    ),
    version="4.0.0",
)


class ExtractRequest(BaseModel):
    text: str = Field(
        description="Raw document text to extract. Whitespace-only values are rejected.",
        examples=[
            "TAX INVOICE\nVendor: Acme Supplies Pvt Ltd\nInvoice No: INV-2048\nGrand Total: INR 6112.40"
        ],
    )
    document_type: DocumentType = Field(
        default="auto",
        description="Force a schema, or use auto to classify the text first.",
        examples=["auto"],
    )

    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "text": (
                        "TAX INVOICE\nVendor: Acme Supplies Pvt Ltd\n"
                        "Customer: Northwind Traders\nInvoice No: INV-2048\n"
                        "Invoice Date: 2026-11-03\nDue Date: 2026-11-17\n"
                        "Tax: 932.40\nGrand Total: INR 6112.40"
                    ),
                    "document_type": "auto",
                }
            ]
        }
    )


class ExtractResponse(BaseModel):
    document_type: ResolvedDocumentType = Field(
        description="Schema used for extraction after optional auto-detection."
    )
    data: dict[str, Any] = Field(description="Validated fields for the resolved document type.")
    missing_fields: list[str] = Field(
        description="Schema keys whose extracted value is null, in schema field order."
    )

    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "document_type": "invoice",
                    "data": {
                        "vendor_name": "Acme Supplies Pvt Ltd",
                        "customer_name": "Northwind Traders",
                        "invoice_number": "INV-2048",
                        "invoice_date": "2026-11-03",
                        "due_date": "2026-11-17",
                        "total_amount": {"amount": "6112.40", "currency": "INR"},
                        "tax_amount": "932.40",
                    },
                    "missing_fields": [],
                }
            ]
        }
    )


class ErrorResponse(BaseModel):
    detail: str = Field(description="Human-readable error message without stack traces.")


class HealthResponse(BaseModel):
    status: Literal["ok"]
    model_name: str


EXTRACT_EXAMPLES = {
    "invoice_auto": {
        "summary": "Auto-detect an invoice",
        "value": {
            "text": (
                "TAX INVOICE\nVendor: Acme Supplies Pvt Ltd\n"
                "Customer: Northwind Traders\nInvoice No: INV-2048\n"
                "Invoice Date: 2026-11-03\nDue Date: 2026-11-17\n"
                "Tax: 932.40\nGrand Total: INR 6112.40"
            ),
            "document_type": "auto",
        },
    },
    "email": {
        "summary": "Extract an email",
        "value": {
            "text": (
                "From: Priya Nair <priya.nair@northwind.example>\n"
                "To: Accounts Team\n"
                "Subject: Invoice INV-2048 payment schedule\n"
                "Date: 4 November 2026\n\n"
                "Please confirm receipt of invoice INV-2048."
            ),
            "document_type": "email",
        },
    },
    "job_post": {
        "summary": "Extract a job post",
        "value": {
            "text": (
                "Job Posting\nCompany: Riverstone Labs\n"
                "Job Title: Backend Engineer\nLocation: Bengaluru, India\n"
                "Salary: USD 90000 to USD 110000\n"
                "Required skills: Python, FastAPI, PostgreSQL\n"
                "Application deadline: 15 December 2026\n"
                "Contact email: jobs@riverstone.example"
            ),
            "document_type": "job_post",
        },
    },
}


def _error_response(status_code: int, detail: str) -> JSONResponse:
    return JSONResponse(status_code=status_code, content={"detail": detail})


def _exception_chain(exc: BaseException) -> list[BaseException]:
    chain: list[BaseException] = []
    current: BaseException | None = exc
    seen: set[int] = set()
    while current is not None and id(current) not in seen:
        chain.append(current)
        seen.add(id(current))
        current = current.__cause__ or current.__context__
    return chain


def _is_timeout(exc: BaseException) -> bool:
    for item in _exception_chain(exc):
        name = type(item).__name__.lower()
        message = str(item).lower()
        code = getattr(item, "code", None)
        if code in {408, 504} or "timeout" in name or "timed out" in message:
            return True
    return False


def _is_rate_limit(exc: BaseException) -> bool:
    for item in _exception_chain(exc):
        message = str(item).lower()
        code = getattr(item, "code", None)
        if code == 429 or "resource_exhausted" in message or "rate limit" in message:
            return True
    return False


def _is_validation_failure(exc: BaseException) -> bool:
    return any(
        isinstance(item, (ValidationError, InstructorRetryException))
        for item in _exception_chain(exc)
    )


@app.exception_handler(RequestValidationError)
async def request_validation_handler(
    request: Request, exc: RequestValidationError
) -> JSONResponse:
    return _error_response(422, "Request body failed validation.")


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    logger.exception("Unhandled API error")
    return _error_response(502, "The extraction service failed unexpectedly.")


@app.get(
    "/health",
    response_model=HealthResponse,
    responses={200: {"description": "Service is reachable."}},
    summary="Health check",
)
def health() -> HealthResponse:
    settings = get_settings()
    return HealthResponse(status="ok", model_name=settings.model_name)


@app.post(
    "/extract",
    response_model=ExtractResponse,
    responses={
        400: {"model": ErrorResponse, "description": "Empty or oversized text."},
        422: {"model": ErrorResponse, "description": "Invalid request or extraction validation failure."},
        502: {"model": ErrorResponse, "description": "LLM timeout, rate limit, or upstream failure."},
    },
    summary="Extract structured document fields",
)
def extract(
    payload: Annotated[ExtractRequest, Body(openapi_examples=EXTRACT_EXAMPLES)],
) -> ExtractResponse:
    settings = get_settings()
    text = payload.text
    if not text.strip():
        raise HTTPException(
            status_code=400,
            detail="text must not be empty or whitespace-only.",
        )
    if len(text) > settings.max_text_length:
        raise HTTPException(
            status_code=400,
            detail=(
                f"text exceeds the maximum length of {settings.max_text_length} characters."
            ),
        )

    try:
        result = extract_data(text, document_type=payload.document_type)
    except HTTPException:
        raise
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("Extraction failed")
        if _is_timeout(exc):
            raise HTTPException(
                status_code=502,
                detail="The language model request timed out.",
            ) from exc
        if _is_rate_limit(exc):
            raise HTTPException(
                status_code=502,
                detail="The language model rate limit was exceeded. Try again later.",
            ) from exc
        if _is_validation_failure(exc):
            raise HTTPException(
                status_code=422,
                detail="The extracted data failed schema validation.",
            ) from exc
        if isinstance(exc, genai_errors.APIError):
            raise HTTPException(
                status_code=502,
                detail="The language model request failed.",
            ) from exc
        raise HTTPException(
            status_code=502,
            detail="The language model request failed.",
        ) from exc

    return ExtractResponse.model_validate(result)
