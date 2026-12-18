"""Extract validated invoice, email, or job-post data from messy text."""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from typing import Any

import instructor
from google import genai
from google.genai import types
from instructor import Mode
from pydantic import BaseModel

from config import get_settings
from schemas import EmailSchema, InvoiceSchema, JobPostSchema

DOCUMENT_TYPES = ("invoice", "email", "job_post")

SCHEMA_BY_TYPE: dict[str, type[BaseModel]] = {
    "invoice": InvoiceSchema,
    "email": EmailSchema,
    "job_post": JobPostSchema,
}

CLASSIFIER_PATTERNS: dict[str, tuple[tuple[str, int], ...]] = {
    "invoice": (
        (r"\btax invoice\b", 6),
        (r"\binvoice\b", 5),
        (r"\binv(?:oice)?\s*(?:no\.?|number|#)", 4),
        (r"\binv#", 4),
        (r"\bgrand total\b", 3),
        (r"\btotal payable\b", 3),
        (r"\bbill to\b", 3),
        (r"\bamount due\b", 3),
        (r"\bvendor\b", 2),
        (r"\bgst\b", 2),
        (r"\bdue date\b", 2),
    ),
    "email": (
        (r"(?m)^from\s*:", 5),
        (r"(?m)^to\s*:", 4),
        (r"(?m)^subject\s*:", 5),
        (r"(?m)^cc\s*:", 3),
        (r"(?m)^sent\s*:", 3),
        (r"(?m)^date\s*:", 2),
        (r"\bdear\b", 2),
        (r"\bregards\b", 2),
        (r"\baction items?\b", 2),
    ),
    "job_post": (
        (r"\bjob title\b", 5),
        (r"\bwe(?:'re| are) hiring\b", 5),
        (r"\bjob post(?:ing)?\b", 5),
        (r"\brequired skills\b", 4),
        (r"\bresponsibilities\b", 3),
        (r"\bqualifications\b", 3),
        (r"\bapply (?:by|before|at)\b", 3),
        (r"\bapplication deadline\b", 4),
        (r"\bsalary\b", 2),
        (r"\bfull[- ]time\b", 2),
        (r"\bremote\b", 1),
    ),
}

SYSTEM_PROMPT = (
    "You extract structured fields from messy {document_type} text. "
    "Follow the schema field descriptions exactly. "
    "If a field is not explicitly present in the source text, return null. "
    "Do not guess, infer, or calculate missing values."
)

USER_PROMPT = """Extract the {document_type} fields from the text below.

--- DOCUMENT TEXT ---
{text}
"""


def get_instructor_client() -> Any:
    settings = get_settings()
    raw_client = genai.Client(
        api_key=settings.gemini_api_key,
        http_options=types.HttpOptions(timeout=60_000),
    )
    return instructor.from_genai(
        raw_client,
        model=settings.model_name,
        mode=Mode.JSON,
    )


def detect_document_type(raw_text: str) -> str:
    """Classify raw text as email, invoice, or job_post using keyword scores."""
    text = raw_text.strip()
    if not text:
        raise ValueError("Document text is empty.")

    scores = {
        document_type: sum(
            weight
            for pattern, weight in patterns
            if re.search(pattern, text, flags=re.IGNORECASE)
        )
        for document_type, patterns in CLASSIFIER_PATTERNS.items()
    }
    best_type = max(DOCUMENT_TYPES, key=lambda name: (scores[name], -DOCUMENT_TYPES.index(name)))
    if scores[best_type] <= 0:
        raise ValueError(
            "Could not classify document type as email, invoice, or job_post."
        )
    return best_type


def missing_fields_for(model: BaseModel) -> list[str]:
    """Return schema keys whose value is None, in schema field order."""
    return [
        name
        for name in type(model).model_fields
        if getattr(model, name) is None
    ]


def _resolve_document_type(raw_text: str, document_type: str) -> str:
    normalized = document_type.strip().lower()
    if normalized == "auto":
        return detect_document_type(raw_text)
    if normalized not in SCHEMA_BY_TYPE:
        raise ValueError(
            "document_type must be 'auto', 'invoice', 'email', or 'job_post'."
        )
    return normalized


def extract_data(
    raw_text: str,
    document_type: str = "auto",
    client: Any | None = None,
) -> dict[str, Any]:
    """Extract, validate, and wrap data for the chosen or detected document type."""
    source = raw_text.strip()
    if not source:
        raise ValueError("Document text is empty.")

    resolved_type = _resolve_document_type(source, document_type)
    schema = SCHEMA_BY_TYPE[resolved_type]
    instructor_client = client or get_instructor_client()
    extracted = instructor_client.create(
        response_model=schema,
        messages=[
            {
                "role": "system",
                "content": SYSTEM_PROMPT.format(document_type=resolved_type),
            },
            {
                "role": "user",
                "content": USER_PROMPT.format(
                    document_type=resolved_type,
                    text=source,
                ),
            },
        ],
        max_retries=2,
    )
    return {
        "document_type": resolved_type,
        "data": extracted.model_dump(mode="json"),
        "missing_fields": missing_fields_for(extracted),
    }


def extract_invoice(text: str, client: Any | None = None) -> dict[str, Any]:
    """Extract a validated invoice. Kept for Step 2 callers."""
    result = extract_data(text, document_type="invoice", client=client)
    return {
        "data": result["data"],
        "missing_fields": result["missing_fields"],
    }


def read_input_text() -> str:
    if sys.stdin.isatty():
        eof_hint = "Ctrl+Z, then Enter" if os.name == "nt" else "Ctrl+D"
        print(
            f"Paste messy document text, then press {eof_hint} to send:",
            file=sys.stderr,
        )
    text = sys.stdin.read().strip()
    if not text:
        sys.exit("No input text provided.")
    return text


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Extract validated invoice, email, or job-post data."
    )
    parser.add_argument(
        "--type",
        default="auto",
        choices=("auto", "invoice", "email", "job_post"),
        help="Document type. Default is auto-detect.",
    )
    args = parser.parse_args()
    try:
        result = extract_data(read_input_text(), document_type=args.type)
    except Exception as exc:
        sys.exit(f"Extraction failed: {exc}")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
