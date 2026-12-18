"""Pydantic v2 schemas for invoice extraction."""

from __future__ import annotations

import re
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from typing import Optional

from pydantic import BaseModel, Field, field_validator

DATE_FORMATS = (
    "%Y-%m-%d",
    "%Y/%m/%d",
    "%d/%m/%Y",
    "%d-%m-%Y",
    "%d.%m.%Y",
    "%d %b %Y",
    "%d %B %Y",
    "%d-%b-%Y",
    "%d-%B-%Y",
    "%d %b, %Y",
    "%d %B, %Y",
    "%b %d, %Y",
    "%B %d, %Y",
    "%b %d %Y",
    "%B %d %Y",
    "%m/%d/%Y",
    "%m-%d-%Y",
)

CURRENCY_ALIASES = {
    "RS": "INR",
    "RS.": "INR",
    "INR": "INR",
    "₹": "INR",
    "RUPEE": "INR",
    "RUPEES": "INR",
    "USD": "USD",
    "US$": "USD",
    "$": "USD",
    "EUR": "EUR",
    "€": "EUR",
    "GBP": "GBP",
    "£": "GBP",
}


def _clean_date_text(value: str) -> str:
    text = value.strip()
    text = re.sub(r"(\d+)(st|nd|rd|th)", r"\1", text, flags=re.IGNORECASE)
    text = re.sub(r"\s+", " ", text)
    return text.replace(",", ", ").replace("  ", " ").strip(" ,")


def normalize_iso_date(value: object) -> Optional[str]:
    """Return YYYY-MM-DD, or None when the input is empty."""
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.date().isoformat()
    if isinstance(value, date):
        return value.isoformat()
    if not isinstance(value, str):
        raise ValueError(f"Unsupported date value: {value!r}")

    text = value.strip()
    if not text or text.lower() in {"null", "none", "n/a", "na", "-"}:
        return None

    cleaned = _clean_date_text(text)
    for fmt in DATE_FORMATS:
        try:
            return datetime.strptime(cleaned, fmt).date().isoformat()
        except ValueError:
            continue

    raise ValueError(
        f"Could not normalize date {value!r} to ISO-8601 (YYYY-MM-DD)."
    )


class MoneyAmount(BaseModel):
    """A monetary value with an explicit currency code."""

    amount: Decimal = Field(
        description=(
            "Numeric money amount with no currency symbol or thousands separators. "
            "Return null for the parent total_amount object if the amount is not "
            "explicitly present. Do not guess or calculate a total."
        )
    )
    currency: str = Field(
        description=(
            "ISO 4217 currency code such as INR, USD, EUR, or GBP. "
            "Map symbols like Rs, ₹, or $ only when the document makes the "
            "currency explicit. Return null for the parent total_amount object "
            "if the currency is not explicitly present. Do not guess."
        )
    )

    @field_validator("amount", mode="before")
    @classmethod
    def normalize_amount(cls, value: object) -> object:
        if value is None or isinstance(value, Decimal):
            return value
        if isinstance(value, (int, float)):
            return Decimal(str(value))
        if isinstance(value, str):
            match = re.search(r"-?\d+(?:\.\d+)?", value.replace(",", ""))
            if not match:
                raise ValueError(f"Invalid money amount: {value!r}")
            try:
                return Decimal(match.group(0))
            except InvalidOperation as exc:
                raise ValueError(f"Invalid money amount: {value!r}") from exc
        return value

    @field_validator("currency", mode="before")
    @classmethod
    def normalize_currency(cls, value: object) -> object:
        if value is None:
            return value
        if not isinstance(value, str):
            return value
        key = value.strip().upper()
        return CURRENCY_ALIASES.get(key, key)


class InvoiceSchema(BaseModel):
    """Structured invoice fields extracted from messy source text."""

    vendor_name: Optional[str] = Field(
        default=None,
        description=(
            "Vendor, seller, or supplier name as written on the invoice. "
            "Return null if the vendor name is not explicitly present. Do not guess."
        ),
    )
    customer_name: Optional[str] = Field(
        default=None,
        description=(
            "Customer, buyer, or bill-to name as written on the invoice. "
            "Return null if the customer name is not explicitly present. Do not guess."
        ),
    )
    invoice_number: Optional[str] = Field(
        default=None,
        description=(
            "Invoice identifier or number exactly as written. "
            "Return null if the invoice number is not explicitly present. Do not guess."
        ),
    )
    invoice_date: Optional[str] = Field(
        default=None,
        description=(
            "Invoice issue date, normalized to ISO-8601 YYYY-MM-DD. "
            "Return null if the invoice date is not explicitly present. Do not guess."
        ),
    )
    due_date: Optional[str] = Field(
        default=None,
        description=(
            "Payment due date, normalized to ISO-8601 YYYY-MM-DD. "
            "Return null if the due date is not explicitly present. Do not guess "
            "or infer a due date from payment terms."
        ),
    )
    total_amount: Optional[MoneyAmount] = Field(
        default=None,
        description=(
            "Invoice grand total as {amount, currency}. "
            "Return null if the total amount is not explicitly present. "
            "Do not guess, sum line items, or invent a currency."
        ),
    )
    tax_amount: Optional[Decimal] = Field(
        default=None,
        description=(
            "Tax amount as a number, without currency symbols. "
            "Return null if the tax amount is not explicitly present. "
            "Do not guess or calculate tax from a percentage."
        ),
    )

    @field_validator(
        "vendor_name",
        "customer_name",
        "invoice_number",
        mode="before",
    )
    @classmethod
    def empty_strings_to_none(cls, value: object) -> object:
        if isinstance(value, str) and not value.strip():
            return None
        if isinstance(value, str) and value.strip().lower() in {
            "null",
            "none",
            "n/a",
            "na",
        }:
            return None
        return value

    @field_validator("invoice_date", "due_date", mode="before")
    @classmethod
    def normalize_dates(cls, value: object) -> Optional[str]:
        return normalize_iso_date(value)

    @field_validator("tax_amount", mode="before")
    @classmethod
    def normalize_tax_amount(cls, value: object) -> object:
        if value is None:
            return None
        if isinstance(value, str) and value.strip().lower() in {
            "",
            "null",
            "none",
            "n/a",
            "na",
            "-",
        }:
            return None
        if isinstance(value, Decimal):
            return value
        if isinstance(value, (int, float)):
            return Decimal(str(value))
        if isinstance(value, str):
            match = re.search(r"-?\d+(?:\.\d+)?", value.replace(",", ""))
            if not match:
                return None
            try:
                return Decimal(match.group(0))
            except InvalidOperation as exc:
                raise ValueError(f"Invalid tax amount: {value!r}") from exc
        return value
