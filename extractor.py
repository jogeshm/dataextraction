"""Extract a validated InvoiceSchema from messy invoice text."""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any

import instructor
from dotenv import load_dotenv
from google import genai
from instructor import Mode

from schemas import InvoiceSchema

SYSTEM_PROMPT = (
    "You extract invoice fields from messy text. "
    "Follow the schema field descriptions exactly. "
    "If a field is not explicitly present in the source text, return null. "
    "Do not guess, infer, or calculate missing values."
)

USER_PROMPT = """Extract the invoice fields from the text below.

--- INVOICE TEXT ---
{text}
"""


def _load_config() -> tuple[str, str]:
    load_dotenv(Path(__file__).resolve().parent / ".env")
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    model_name = os.getenv("MODEL_NAME", "").strip()
    if not api_key:
        raise RuntimeError(
            "Missing GEMINI_API_KEY. Copy .env.example to .env and set your values."
        )
    if not model_name:
        raise RuntimeError(
            "Missing MODEL_NAME. Copy .env.example to .env and set your values."
        )
    return api_key, model_name


def get_instructor_client() -> Any:
    api_key, model_name = _load_config()
    raw_client = genai.Client(api_key=api_key)
    return instructor.from_genai(
        raw_client,
        model=model_name,
        mode=Mode.JSON,
    )


def missing_fields_for(invoice: InvoiceSchema) -> list[str]:
    """Return schema keys whose value is None, in schema field order."""
    return [
        name
        for name in InvoiceSchema.model_fields
        if getattr(invoice, name) is None
    ]


def extract_invoice(text: str, client: Any | None = None) -> dict[str, Any]:
    """Extract, validate, and wrap invoice data plus missing field names."""
    source = text.strip()
    if not source:
        raise ValueError("Invoice text is empty.")

    instructor_client = client or get_instructor_client()
    invoice = instructor_client.create(
        response_model=InvoiceSchema,
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": USER_PROMPT.format(text=source)},
        ],
        max_retries=2,
    )
    return {
        "data": invoice.model_dump(mode="json"),
        "missing_fields": missing_fields_for(invoice),
    }


def read_input_text() -> str:
    if sys.stdin.isatty():
        eof_hint = "Ctrl+Z, then Enter" if os.name == "nt" else "Ctrl+D"
        print(
            f"Paste messy invoice text, then press {eof_hint} to send:",
            file=sys.stderr,
        )
    text = sys.stdin.read().strip()
    if not text:
        sys.exit("No input text provided.")
    return text


def main() -> None:
    argparse.ArgumentParser(
        description="Extract a validated invoice object from messy stdin text."
    ).parse_args()
    try:
        result = extract_invoice(read_input_text())
    except Exception as exc:
        sys.exit(f"Invoice extraction failed: {exc}")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
