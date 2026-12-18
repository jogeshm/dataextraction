"""Shared pytest fixtures for the extraction API test suite."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from main import app

FIXTURES_DIR = Path(__file__).resolve().parent / "fixtures"


def load_document_fixtures() -> list[dict]:
    fixtures = []
    for path in sorted(FIXTURES_DIR.glob("*.json")):
        payload = json.loads(path.read_text(encoding="utf-8"))
        payload["fixture_name"] = path.stem
        fixtures.append(payload)
    return fixtures


@pytest.fixture(scope="session")
def api_client() -> TestClient:
    return TestClient(app)


@pytest.fixture(scope="session")
def document_fixtures() -> list[dict]:
    fixtures = load_document_fixtures()
    assert 10 <= len(fixtures) <= 12
    return fixtures
