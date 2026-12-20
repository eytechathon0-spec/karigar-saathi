from __future__ import annotations

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("httpx")
pytest.importorskip("sqlalchemy")

from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app


@pytest.fixture
def client(tmp_path):
    settings = Settings(
        _env_file=None,
        environment="test",
        database_url=f"sqlite:///{tmp_path / 'test.db'}",
        rate_limit_per_minute=1000,
    )
    with TestClient(create_app(settings)) as test_client:
        yield test_client


def test_health_reports_ruleset_and_database(client: TestClient) -> None:
    response = client.get("/api/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["rules_loaded"] > 0
    assert body["database"] == "ok"
    assert "X-Request-ID" in response.headers


def test_evaluate_conflict_scenario(client: TestClient) -> None:
    observations = [
        {"fact": "state", "value": "Uttar Pradesh"},
        {"fact": "supply_category", "value": "goods"},
        {"fact": "hsn_code", "value": "741980"},
        {"fact": "manufacturing_method", "value": "handmade"},
        {"fact": "inter_state_sales", "value": True},
        {"fact": "ecommerce_sales", "value": False},
        {"fact": "annual_turnover", "value": 1500000, "source_type": "spoken"},
        {"fact": "annual_turnover", "value": 3200000, "source_type": "document"},
    ]
    response = client.post("/api/gst/evaluate", json={"observations": observations, "as_of": "2026-12-20"})
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "HUMAN_REVIEW"
    assert body["conflicts"][0]["fact"] == "annual_turnover"


def test_invalid_fact_value_returns_structured_error(client: TestClient) -> None:
    response = client.post("/api/gst/evaluate", json={"observations": [{"fact": "handmade_percentage", "value": 150}]})
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "invalid_fact"


def test_unknown_field_rejected(client: TestClient) -> None:
    response = client.post("/api/gst/evaluate", json={"observations": [], "extra": 1})
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"


def test_rules_endpoint_lists_citations(client: TestClient) -> None:
    body = client.get("/api/gst/rules").json()
    assert all(rule["citation"]["source_url"].startswith("https://") for rule in body["rules"])


def test_rate_limit_returns_429(tmp_path) -> None:
    settings = Settings(_env_file=None, database_url=f"sqlite:///{tmp_path / 't.db'}", rate_limit_per_minute=2)
    with TestClient(create_app(settings)) as limited:
        codes = [limited.get("/api/gst/rules").status_code for _ in range(3)]
    assert codes == [200, 200, 429]


def test_oversized_body_rejected(tmp_path) -> None:
    settings = Settings(_env_file=None, database_url=f"sqlite:///{tmp_path / 't.db'}", max_request_bytes=1024)
    with TestClient(create_app(settings)) as small:
        response = small.post("/api/gst/evaluate", content=b"x" * 2048, headers={"content-type": "application/json"})
    assert response.status_code == 413
