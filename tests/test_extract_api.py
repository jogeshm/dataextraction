"""API tests for schema validity, auto-routing, and null missing fields."""

from __future__ import annotations

import re

import pytest

from extractor import detect_document_type
from schemas import SCHEMA_FIELDS, EmailSchema, InvoiceSchema, JobPostSchema
from tests.conftest import load_document_fixtures

ISO_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
SCHEMA_BY_TYPE = {
    "invoice": InvoiceSchema,
    "email": EmailSchema,
    "job_post": JobPostSchema,
}
DATE_FIELDS = {
    "invoice": ("invoice_date", "due_date"),
    "email": ("date_sent",),
    "job_post": ("application_deadline",),
}

FIXTURES = load_document_fixtures()


def test_health(api_client) -> None:
    response = api_client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_empty_text_is_rejected(api_client) -> None:
    response = api_client.post(
        "/extract",
        json={"text": "   ", "document_type": "auto"},
    )
    assert response.status_code == 400
    assert "empty" in response.json()["detail"].lower()


@pytest.mark.parametrize("fixture", FIXTURES, ids=[item["fixture_name"] for item in FIXTURES])
def test_auto_routing_without_llm(fixture: dict) -> None:
    detected = detect_document_type(fixture["text"])
    assert detected == fixture["expected_document_type"]


@pytest.mark.parametrize("fixture", FIXTURES, ids=[item["fixture_name"] for item in FIXTURES])
def test_extract_fixture(api_client, fixture: dict) -> None:
    response = api_client.post(
        "/extract",
        json={"text": fixture["text"], "document_type": "auto"},
    )
    assert response.status_code == 200, response.text
    payload = response.json()

    expected_type = fixture["expected_document_type"]
    assert payload["document_type"] == expected_type

    schema = SCHEMA_BY_TYPE[expected_type]
    validated = schema.model_validate(payload["data"])
    data = validated.model_dump(mode="json")
    assert list(data) == SCHEMA_FIELDS[expected_type]

    none_keys = [key for key, value in data.items() if value is None]
    assert payload["missing_fields"] == none_keys

    for field in fixture.get("must_be_null", []):
        assert data[field] is None, f"{field} was hallucinated: {data[field]!r}"
        assert field in payload["missing_fields"]

    for field in fixture.get("must_be_present", []):
        assert data[field] not in (None, "", []), f"{field} should be present"

    for field in DATE_FIELDS[expected_type]:
        value = data[field]
        if value is not None:
            assert ISO_DATE.match(value), f"{field} is not ISO-8601: {value}"
