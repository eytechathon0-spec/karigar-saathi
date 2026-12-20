from __future__ import annotations

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("httpx")
pytest.importorskip("sqlalchemy")

from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app
from tests.account_fixtures import HANDICRAFT_15_LAKH


@pytest.fixture
def client(tmp_path):
    settings = Settings(
        _env_file=None,
        environment="test",
        database_url=f"sqlite:///{tmp_path / 'api.db'}",
        rate_limit_per_minute=1000,
        auto_create_tables=True,
        jwt_secret="t" * 40,
    )
    with TestClient(create_app(settings)) as test_client:
        yield test_client


def register(client: TestClient, phone: str = "9876543210") -> dict[str, str]:
    response = client.post(
        "/api/auth/register",
        json={"phone": phone, "pin": "4827", "name": "Noor", "language": "hi", "consent": True},
    )
    assert response.status_code == 201, response.text
    return {"Authorization": f"Bearer {response.json()['token']}"}


def finished_conversation(client: TestClient) -> str:
    session_id = client.post("/api/sessions").json()["id"]
    client.post(f"/api/sessions/{session_id}/messages", json={"text": HANDICRAFT_15_LAKH})
    client.post(f"/api/sessions/{session_id}/answers", json={"fact": "hsn_code", "value": "741980"})
    return session_id


def test_account_lifecycle(client: TestClient) -> None:
    headers = register(client)
    me = client.get("/api/me", headers=headers).json()
    assert me["phone"] == "+91 98XXXXXX10"
    assert "pin" not in str(me).lower()

    saved = client.post("/api/me/assessments", json={"session_id": finished_conversation(client)}, headers=headers)
    assert saved.status_code == 201
    assessment_id = saved.json()["id"]
    assert saved.json()["pathway"] == "HANDICRAFT_EXEMPTION"
    assert saved.json()["highlights"]["annual_turnover"] == 1500000

    listed = client.get("/api/me/assessments", headers=headers).json()
    assert [a["id"] for a in listed] == [assessment_id]
    detail = client.get(f"/api/me/assessments/{assessment_id}", headers=headers).json()
    assert detail["decision"]["pathway"] == "HANDICRAFT_EXEMPTION"
    assert any(f["name"] == "annual_turnover" for f in detail["facts"])

    resumed = client.post(f"/api/me/assessments/{assessment_id}/resume", headers=headers)
    assert resumed.status_code == 200
    assert client.get(f"/api/sessions/{resumed.json()['id']}").status_code == 200

    scenarios = client.get("/api/policy/scenarios").json()
    assert {s["id"] for s in scenarios} == {"handicraft_limit_10_lakh", "goods_limit_50_lakh"}
    simulated = client.post(
        "/api/me/policy-simulations", json={"scenario": "handicraft_limit_10_lakh"}, headers=headers
    ).json()
    assert simulated == {"scenario": "handicraft_limit_10_lakh", "assessments_checked": 1, "notifications_created": 1}
    inbox = client.get("/api/me/notifications", headers=headers).json()
    assert inbox["unread"] == 1
    assert inbox["items"][0]["payload"]["after"]["pathway"] == "REGULAR_REGISTRATION"
    assert client.post("/api/me/notifications/read", json={}, headers=headers).json() == {"updated": 1}

    exported = client.get("/api/me/export", headers=headers).json()
    assert len(exported["assessments"]) == 1
    assert client.delete("/api/me", headers=headers).status_code == 204
    assert client.get("/api/me", headers=headers).status_code == 401


def test_login_errors_and_auth_required(client: TestClient) -> None:
    register(client)
    assert (
        client.post(
            "/api/auth/register", json={"phone": "9876543210", "pin": "5938", "name": "X", "consent": True}
        ).status_code
        == 409
    )
    wrong = client.post("/api/auth/login", json={"phone": "9876543210", "pin": "0000"})
    assert wrong.status_code == 401
    assert wrong.json()["error"]["code"] == "bad_credentials"
    assert client.post("/api/auth/login", json={"phone": "9876543210", "pin": "4827"}).status_code == 200
    assert client.get("/api/me/assessments").status_code == 401
    assert (
        client.get("/api/me", headers={"Authorization": "Bearer nonsense"}).json()["error"]["code"] == "invalid_token"
    )


def test_users_cannot_see_each_other(client: TestClient) -> None:
    owner = register(client)
    other = register(client, "9123456780")
    assessment_id = client.post(
        "/api/me/assessments", json={"session_id": finished_conversation(client)}, headers=owner
    ).json()["id"]
    assert client.get(f"/api/me/assessments/{assessment_id}", headers=other).status_code == 404
    assert client.get("/api/me/assessments", headers=other).json() == []


def test_unknown_scenario(client: TestClient) -> None:
    headers = register(client)
    response = client.post("/api/me/policy-simulations", json={"scenario": "nope"}, headers=headers)
    assert response.status_code == 404
