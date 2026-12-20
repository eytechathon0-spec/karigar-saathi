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


def test_full_assessment_over_http(client: TestClient) -> None:
    created = client.post("/api/sessions")
    assert created.status_code == 201
    session = created.json()
    assert session["question"]["fact"] == "state"
    session_id = session["id"]

    turn = client.post(
        f"/api/sessions/{session_id}/messages",
        json={
            "text": "Main Moradabad mein peetal ka artware haath se banata hoon. Jaipur bhi bhejta hoon. "
            "Turnover 15 lakh. Online nahi bechta.",
            "input_mode": "spoken",
        },
    )
    assert turn.status_code == 200
    body = turn.json()
    assert body["turn"]["understood"] is True
    assert body["session"]["question"]["fact"] == "hsn_code"
    assert body["session"]["question"]["suggestion"]["hsn"] == "741980"

    answered = client.post(f"/api/sessions/{session_id}/answers", json={"fact": "hsn_code", "value": "741980"})
    assert answered.status_code == 200
    assert answered.json()["session"]["decision"]["pathway"] == "HANDICRAFT_EXEMPTION"

    conflict = client.post(
        f"/api/sessions/{session_id}/observations",
        json={"fact": "annual_turnover", "value": 3200000, "source_type": "document"},
    )
    assert conflict.json()["session"]["decision"]["status"] == "HUMAN_REVIEW"

    edited = client.patch(f"/api/sessions/{session_id}/facts/annual_turnover", json={"value": 3200000})
    assert edited.status_code == 200
    assert edited.json()["session"]["decision"]["pathway"] == "REGULAR_REGISTRATION"

    fetched = client.get(f"/api/sessions/{session_id}")
    assert fetched.status_code == 200
    assert len(fetched.json()["turns"]) == 4

    assert client.delete(f"/api/sessions/{session_id}").status_code == 204
    assert client.get(f"/api/sessions/{session_id}").status_code == 404


def test_catalog(client: TestClient) -> None:
    response = client.get("/api/sessions/catalog")
    assert response.status_code == 200
    assert "Uttar Pradesh" in response.json()["states"]


def test_unknown_session_returns_structured_404(client: TestClient) -> None:
    response = client.get("/api/sessions/doesnotexist123")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"


def test_invalid_answer_returns_422(client: TestClient) -> None:
    session_id = client.post("/api/sessions").json()["id"]
    response = client.post(
        f"/api/sessions/{session_id}/answers",
        json={"fact": "manufacturing_method", "value": "robot"},
    )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "unprocessable"


def test_empty_message_is_rejected(client: TestClient) -> None:
    session_id = client.post("/api/sessions").json()["id"]
    response = client.post(f"/api/sessions/{session_id}/messages", json={"text": ""})
    assert response.status_code == 422


def test_understanding_status_without_key(client: TestClient) -> None:
    body = client.get("/api/understanding/status").json()
    assert body["llm_available"] is False
    assert body["rule_languages"] == ["en", "hi", "hi-Latn"]


def test_message_accepts_a_language_hint(client: TestClient) -> None:
    session_id = client.post("/api/sessions").json()["id"]
    response = client.post(
        f"/api/sessions/{session_id}/messages", json={"text": "Turnover 15 lakh hai", "language": "hi-Latn"}
    )
    assert response.status_code == 200
    assert response.json()["turn"]["captured"][0]["method"] == "rules"
