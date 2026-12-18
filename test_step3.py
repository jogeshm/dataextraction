"""Run mixed email, invoice, and job-post snippets through auto extraction."""

from __future__ import annotations

import json
from typing import Any

from extractor import detect_document_type, extract_data, get_instructor_client
from schemas import SCHEMA_FIELDS

COMPLETE_EMAIL = """
From: Priya Nair <priya.nair@northwind.example>
To: Accounts Team
Subject: Invoice INV-2048 payment schedule
Date: 4 November 2026

Hi team,
Please confirm receipt of invoice INV-2048 and share the payment date.
Action items:
- Confirm receipt by Friday
- Send the remittance advice

Regards,
Priya Nair
"""

EMAIL_MISSING_ACTIONS_AND_DATE = """
From: leo.martinez@harbor.example
To: Maya Iyer
Subject: Cafe menu proofs

Hello Maya,
The revised menu proofs are attached for your records.

Thanks,
Leo Martinez
"""

COMPLETE_INVOICE = """
TAX INVOICE
Vendor: Acme Supplies Pvt Ltd
Customer: Northwind Traders
Invoice No: INV-2048
Invoice Date: 2026-11-03
Due Date: 2026-11-17
Tax: 932.40
Grand Total: INR 6112.40
"""

INVOICE_MISSING_DUE_AND_TAX = """
Invoice from Blue Oak LLC
Bill to: Harbor & Co
Invoice #: BO-991
Date: 12 January 2026
Amount due: USD 1840.00
Please pay by bank transfer.
"""

COMPLETE_JOB_POST = """
Job Posting
We are hiring a Backend Engineer
Company: Riverstone Labs
Job Title: Backend Engineer
Location: Bengaluru, India (Hybrid)
Salary: USD 90000 to USD 110000
Required skills: Python, FastAPI, PostgreSQL
Application deadline: 15 December 2026
Contact email: jobs@riverstone.example
"""

JOB_POST_MISSING_SALARY_AND_DEADLINE = """
We're hiring!
Company: Northwind Traders
Job Title: Data Analyst
Location: Remote
Required skills: SQL, Excel, Python
Apply at careers@northwind.example
"""

CASES: tuple[dict[str, Any], ...] = (
    {
        "label": "complete email",
        "text": COMPLETE_EMAIL,
        "expected_type": "email",
        "expected_missing": [],
    },
    {
        "label": "email missing actions and date",
        "text": EMAIL_MISSING_ACTIONS_AND_DATE,
        "expected_type": "email",
        "expected_missing": ["date_sent", "action_items"],
    },
    {
        "label": "complete invoice",
        "text": COMPLETE_INVOICE,
        "expected_type": "invoice",
        "expected_missing": [],
    },
    {
        "label": "invoice missing due date and tax",
        "text": INVOICE_MISSING_DUE_AND_TAX,
        "expected_type": "invoice",
        "expected_missing": ["due_date", "tax_amount"],
    },
    {
        "label": "complete job post",
        "text": COMPLETE_JOB_POST,
        "expected_type": "job_post",
        "expected_missing": [],
    },
    {
        "label": "job post missing salary and deadline",
        "text": JOB_POST_MISSING_SALARY_AND_DEADLINE,
        "expected_type": "job_post",
        "expected_missing": ["salary_range", "application_deadline"],
    },
)


def _assert_case(case: dict[str, Any], result: dict[str, Any]) -> None:
    expected_type = case["expected_type"]
    detected = detect_document_type(case["text"])
    if detected != expected_type:
        raise AssertionError(
            f"{case['label']}: detector routed to {detected}, expected {expected_type}"
        )
    if result["document_type"] != expected_type:
        raise AssertionError(
            f"{case['label']}: extractor routed to {result['document_type']}, "
            f"expected {expected_type}"
        )

    expected_keys = SCHEMA_FIELDS[expected_type]
    actual_keys = list(result["data"].keys())
    if actual_keys != expected_keys:
        raise AssertionError(
            f"{case['label']}: schema keys {actual_keys} != {expected_keys}"
        )

    missing = result["missing_fields"]
    expected_missing = case["expected_missing"]
    if missing != expected_missing:
        raise AssertionError(
            f"{case['label']}: missing_fields {missing} != {expected_missing}"
        )

    none_keys = [key for key, value in result["data"].items() if value is None]
    if none_keys != missing:
        raise AssertionError(
            f"{case['label']}: missing_fields {missing} do not match null data keys {none_keys}"
        )


def main() -> None:
    client = get_instructor_client()
    failures: list[str] = []

    for case in CASES:
        print(f"=== {case['label']} ===")
        try:
            result = extract_data(case["text"], document_type="auto", client=client)
            print(json.dumps(result, indent=2))
            _assert_case(case, result)
            print("PASS")
        except Exception as exc:
            failures.append(f"{case['label']}: {exc}")
            print(f"FAIL: {exc}")
        print()

    if failures:
        raise SystemExit("Step 3 verification failed:\n- " + "\n- ".join(failures))
    print("All 6 snippets routed correctly and reported missing fields accurately.")


if __name__ == "__main__":
    main()
