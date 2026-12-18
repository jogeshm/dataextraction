"""Run three hardcoded invoice snippets through the Step 2 extractor."""

from __future__ import annotations

import json

from extractor import extract_invoice, get_instructor_client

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

MISSING_DUE_AND_TAX = """
Invoice from Blue Oak LLC
Bill to: Harbor & Co
Invoice #: BO-991
Date: 12 January 2026
Amount due: USD 1840.00
Please pay by bank transfer.
"""

MESSY_DATE_AND_CURRENCY = """
*** INVOICE ***
From --  Riverstone Cafe
To: Maya Iyer
Inv#  RC/77-A
Dt:  3rd Nov, 2026
Payment due 17-Nov-2026
GST  Rs. 1,125.00
TOTAL PAYABLE:  Rs. 7,375/-
"""

CASES = (
    ("complete", COMPLETE_INVOICE),
    ("missing due date and tax", MISSING_DUE_AND_TAX),
    ("messy date and currency", MESSY_DATE_AND_CURRENCY),
)


def main() -> None:
    client = get_instructor_client()
    for label, snippet in CASES:
        print(f"=== {label} ===")
        result = extract_invoice(snippet, client=client)
        print(json.dumps(result, indent=2))
        print()


if __name__ == "__main__":
    main()
