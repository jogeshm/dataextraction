"""Step 1: verify that the configured LLM can be reached and can read messy text."""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from dotenv import load_dotenv
from google import genai

SAMPLE_INVOICE = """
INVOICE  #INV-2048
From: Acme Supplies Pvt Ltd   GSTIN: 29ABCDE1234F1Z5
Bill To:  Northwind Traders / attn: Priya Nair
Date  03/11/2026    due: 17 Nov 2026
Items:
  widget A  x  4   @  1,250.00
  packing & freight          180
Subtotal INR 5,180.00
Tax 18%   932.40
TOTAL  Rs. 6,112.40
paid? NO   PO ref NW-7781
notes: please remit to acct ending 4412
""".strip()

PROMPT = """Extract the key details from the messy text below.

Find names (people and organizations), dates, and amounts.
Return a short plain-text summary. If a field is missing, say so.

--- TEXT ---
{text}
"""


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Send messy text to the LLM and print the raw response."
    )
    parser.add_argument(
        "--sample",
        action="store_true",
        help="Use the built-in sample invoice instead of reading stdin.",
    )
    return parser.parse_args()


def read_input_text(use_sample: bool) -> str:
    if use_sample:
        return SAMPLE_INVOICE

    if sys.stdin.isatty():
        eof_hint = "Ctrl+Z, then Enter" if os.name == "nt" else "Ctrl+D"
        print(
            f"Paste messy multi-line text, then press {eof_hint} to send:",
            file=sys.stderr,
        )

    text = sys.stdin.read().strip()
    if not text:
        sys.exit("No input text provided. Paste text on stdin or rerun with --sample.")
    return text


def require_env(name: str) -> str:
    value = os.getenv(name, "").strip()
    if not value:
        sys.exit(
            f"Missing {name}. Copy .env.example to .env and set your values."
        )
    return value


def main() -> None:
    args = parse_args()
    load_dotenv(Path(__file__).resolve().parent / ".env")

    api_key = require_env("GEMINI_API_KEY")
    model_name = require_env("MODEL_NAME")
    text = read_input_text(args.sample)

    client = genai.Client(api_key=api_key)
    try:
        response = client.models.generate_content(
            model=model_name,
            contents=PROMPT.format(text=text),
        )
    except Exception as exc:
        sys.exit(f"LLM request failed: {exc}")
    finally:
        client.close()

    print("=== LLM raw response ===")
    print(response.text or "(empty response)")


if __name__ == "__main__":
    main()
