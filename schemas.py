"""Pydantic v2 schemas for invoice, email, and job-post extraction."""

from __future__ import annotations

import re
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from typing import Optional

from pydantic import BaseModel, Field, field_validator, model_validator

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

EMPTY_MARKERS = {"", "null", "none", "n/a", "na", "-"}
EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _is_empty(value: object) -> bool:
    return isinstance(value, str) and value.strip().lower() in EMPTY_MARKERS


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

    if _is_empty(value):
        return None

    cleaned = _clean_date_text(value)
    for fmt in DATE_FORMATS:
        try:
            return datetime.strptime(cleaned, fmt).date().isoformat()
        except ValueError:
            continue

    raise ValueError(
        f"Could not normalize date {value!r} to ISO-8601 (YYYY-MM-DD)."
    )


def parse_decimal_amount(value: object) -> Decimal:
    if isinstance(value, Decimal):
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
    raise ValueError(f"Invalid money amount: {value!r}")


def empty_string_to_none(value: object) -> object:
    if _is_empty(value):
        return None
    return value


def normalize_email(value: object) -> object:
    value = empty_string_to_none(value)
    if value is None:
        return None
    if not isinstance(value, str):
        return value
    email = value.strip()
    if not EMAIL_PATTERN.match(email):
        raise ValueError(f"Invalid email address: {value!r}")
    return email


def normalize_string_list(value: object) -> object:
    if value is None or _is_empty(value):
        return None
    if isinstance(value, str):
        parts = [part.strip() for part in re.split(r"[;\n,]", value) if part.strip()]
        return parts or None
    if isinstance(value, list):
        items = [str(item).strip() for item in value if str(item).strip()]
        return items or None
    return value


class MoneyAmount(BaseModel):
    """A monetary value with an explicit currency code."""

    amount: Decimal = Field(
        description=(
            "Numeric money amount with no currency symbol or thousands separators. "
            "Return null for the parent money object if the amount is not "
            "explicitly present. Do not guess or calculate a total."
        )
    )
    currency: str = Field(
        description=(
            "ISO 4217 currency code such as INR, USD, EUR, or GBP. "
            "Map symbols like Rs, ₹, or $ only when the document makes the "
            "currency explicit. Return null for the parent money object "
            "if the currency is not explicitly present. Do not guess."
        )
    )

    @field_validator("amount", mode="before")
    @classmethod
    def normalize_amount(cls, value: object) -> object:
        if value is None:
            return value
        return parse_decimal_amount(value)

    @field_validator("currency", mode="before")
    @classmethod
    def normalize_currency(cls, value: object) -> object:
        if value is None:
            return value
        if not isinstance(value, str):
            return value
        key = value.strip().upper()
        return CURRENCY_ALIASES.get(key, key)


class SalaryRange(BaseModel):
    """A salary band reused from the shared MoneyAmount type."""

    min_amount: Optional[MoneyAmount] = Field(
        default=None,
        description=(
            "Lower bound of the advertised salary as {amount, currency}. "
            "If only one salary figure is present, use it for both min_amount "
            "and max_amount. Return null if no lower bound is explicitly present. "
            "Do not guess."
        ),
    )
    max_amount: Optional[MoneyAmount] = Field(
        default=None,
        description=(
            "Upper bound of the advertised salary as {amount, currency}. "
            "If only one salary figure is present, use it for both min_amount "
            "and max_amount. Return null if no upper bound is explicitly present. "
            "Do not guess."
        ),
    )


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
        return empty_string_to_none(value)

    @field_validator("invoice_date", "due_date", mode="before")
    @classmethod
    def normalize_dates(cls, value: object) -> Optional[str]:
        return normalize_iso_date(value)

    @field_validator("tax_amount", mode="before")
    @classmethod
    def normalize_tax_amount(cls, value: object) -> object:
        if value is None or _is_empty(value):
            return None
        return parse_decimal_amount(value)


class EmailSchema(BaseModel):
    """Structured email fields extracted from messy source text."""

    sender_name: Optional[str] = Field(
        default=None,
        description=(
            "Display name of the email sender. "
            "Return null if the sender name is not explicitly present. Do not guess."
        ),
    )
    sender_email: Optional[str] = Field(
        default=None,
        description=(
            "Email address of the sender. "
            "Return null if the sender email is not explicitly present. Do not guess."
        ),
    )
    recipient_names: Optional[list[str]] = Field(
        default=None,
        description=(
            "Recipient display names as a list of strings. "
            "Return null if recipient names are not explicitly present. Do not guess."
        ),
    )
    subject: Optional[str] = Field(
        default=None,
        description=(
            "Email subject line. "
            "Return null if the subject is not explicitly present. Do not guess."
        ),
    )
    date_sent: Optional[str] = Field(
        default=None,
        description=(
            "Date the email was sent, normalized to ISO-8601 YYYY-MM-DD. "
            "Return null if the sent date is not explicitly present. Do not guess."
        ),
    )
    action_items: Optional[list[str]] = Field(
        default=None,
        description=(
            "Explicit requested actions or next steps as a list of strings. "
            "Return null if no action items are explicitly present. Do not invent tasks."
        ),
    )
    summary: Optional[str] = Field(
        default=None,
        description=(
            "Short summary of the email body using only stated facts. "
            "Return null if the body has no summarizable content. Do not guess."
        ),
    )

    @field_validator("sender_name", "subject", "summary", mode="before")
    @classmethod
    def empty_strings_to_none(cls, value: object) -> object:
        return empty_string_to_none(value)

    @field_validator("sender_email", mode="before")
    @classmethod
    def validate_sender_email(cls, value: object) -> object:
        return normalize_email(value)

    @field_validator("recipient_names", "action_items", mode="before")
    @classmethod
    def normalize_lists(cls, value: object) -> object:
        return normalize_string_list(value)

    @field_validator("date_sent", mode="before")
    @classmethod
    def normalize_dates(cls, value: object) -> Optional[str]:
        return normalize_iso_date(value)


class JobPostSchema(BaseModel):
    """Structured job-post fields extracted from messy source text."""

    job_title: Optional[str] = Field(
        default=None,
        description=(
            "Job title as advertised. "
            "Return null if the job title is not explicitly present. Do not guess."
        ),
    )
    company_name: Optional[str] = Field(
        default=None,
        description=(
            "Hiring company name. "
            "Return null if the company name is not explicitly present. Do not guess."
        ),
    )
    location: Optional[str] = Field(
        default=None,
        description=(
            "Job location or remote/hybrid wording as written. "
            "Return null if the location is not explicitly present. Do not guess."
        ),
    )
    salary_range: Optional[SalaryRange] = Field(
        default=None,
        description=(
            "Advertised salary range using nested MoneyAmount values. "
            "Return null if salary is not explicitly present. Do not guess a range."
        ),
    )
    required_skills: Optional[list[str]] = Field(
        default=None,
        description=(
            "Required skills explicitly listed in the posting. "
            "Return null if required skills are not explicitly present. Do not guess."
        ),
    )
    application_deadline: Optional[str] = Field(
        default=None,
        description=(
            "Application deadline normalized to ISO-8601 YYYY-MM-DD. "
            "Return null if the deadline is not explicitly present. Do not guess."
        ),
    )
    contact_email: Optional[str] = Field(
        default=None,
        description=(
            "Application or recruiter contact email. "
            "Return null if the contact email is not explicitly present. Do not guess."
        ),
    )

    @field_validator("job_title", "company_name", "location", mode="before")
    @classmethod
    def empty_strings_to_none(cls, value: object) -> object:
        return empty_string_to_none(value)

    @field_validator("required_skills", mode="before")
    @classmethod
    def normalize_skills(cls, value: object) -> object:
        return normalize_string_list(value)

    @field_validator("application_deadline", mode="before")
    @classmethod
    def normalize_dates(cls, value: object) -> Optional[str]:
        return normalize_iso_date(value)

    @field_validator("contact_email", mode="before")
    @classmethod
    def validate_contact_email(cls, value: object) -> object:
        return normalize_email(value)

    @model_validator(mode="after")
    def empty_salary_range_to_none(self) -> JobPostSchema:
        if (
            self.salary_range is not None
            and self.salary_range.min_amount is None
            and self.salary_range.max_amount is None
        ):
            self.salary_range = None
        return self


SCHEMA_FIELDS = {
    "invoice": list(InvoiceSchema.model_fields),
    "email": list(EmailSchema.model_fields),
    "job_post": list(JobPostSchema.model_fields),
}
