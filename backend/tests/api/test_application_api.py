from __future__ import annotations

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("httpx")
pytest.importorskip("sqlalchemy")
pytest.importorskip("multipart")

from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app
from app.speech import SpeechService
from tests.speech_fakes import AUDIO, FakeTranscriber

INTRO = (
    "Main Moradabad, Uttar Pradesh mein peetal ke bartan machine se banata hoon, goods bechta hoon. "
    "Turnover 60 lakh. Delhi bhi bhejta hoon. Dukaan kiraye par hai. Online nahi bechta."
)


def make_client(tmp_path, fake: FakeTranscriber) -> TestClient:
    settings = Settings(
        _env_file=None,
        environment="test",
        database_url=f"sqlite:///{tmp_path / 'test.db'}",
        rate_limit_per_minute=1000,
        max_audio_bytes=50_000,
    )
    return TestClient(create_app(settings, speech=SpeechService(fake, max_bytes=50_000, max_seconds=30)))


def registered_session(client: TestClient) -> str:
    session = client.post("/api/sessions").json()
    body = client.post(f"/api/sessions/{session['id']}/messages", json={"text": INTRO, "input_mode": "typed"}).json()
    view = body["session"]
    for _ in range(8):
        if view["application_available"] or view["question"] is None:
            break
        view = client.post(
            f"/api/sessions/{session['id']}/messages", json={"text": "nahi", "input_mode": "typed"}
        ).json()["session"]
    assert view["application_available"] is True
    return session["id"]


def test_application_is_locked_until_registration_is_required(tmp_path) -> None:
    with make_client(tmp_path, FakeTranscriber()) as client:
        session = client.post("/api/sessions").json()
        assert session["application_available"] is False
        view = client.get(f"/api/sessions/{session['id']}/application").json()
        assert view["available"] is False and view["availability"] == "incomplete"
        refused = client.put(f"/api/sessions/{session['id']}/application", json={"values": {"pan": "ABCPK1234F"}})
        assert refused.status_code == 409
        assert client.get(f"/api/sessions/{session['id']}/application.pdf").status_code == 409


def test_fill_save_and_download(tmp_path) -> None:
    with make_client(tmp_path, FakeTranscriber()) as client:
        session_id = registered_session(client)
        view = client.get(f"/api/sessions/{session_id}/application").json()
        assert view["available"] is True and view["form"] == "FORM GST REG-01"
        saved = client.put(
            f"/api/sessions/{session_id}/application",
            json={"values": {"pan": "abcpk1234f", "mobile": "98765 43210", "email": "bad"}, "spoken": ["mobile"]},
        )
        assert saved.status_code == 200
        body = saved.json()
        assert [error["code"] for error in body["errors"]] == ["invalid_email"]
        fields = {field["id"]: field for section in body["application"]["sections"] for field in section["fields"]}
        assert fields["pan"]["value"] is None and fields["pan"]["display"] == "XXXXXX234F"
        assert fields["mobile"]["value"] == "9876543210" and fields["mobile"]["origin"] == "spoken"
        pdf = client.get(f"/api/sessions/{session_id}/application.pdf")
        assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF")
        assert pdf.headers["content-type"] == "application/pdf"
        assert "reg01-draft" in pdf.headers["content-disposition"]


def test_speak_a_field(tmp_path) -> None:
    fake = FakeTranscriber()
    with make_client(tmp_path, fake) as client:
        session_id = registered_session(client)
        fake.text = "nau aath saat chhe paanch chaar teen do ek shunya"
        response = client.post(
            f"/api/sessions/{session_id}/application/mobile/voice",
            files={"audio": ("speech.webm", AUDIO, "audio/webm")},
            data={"language": "hi-Latn"},
        )
        assert response.status_code == 200
        assert response.json()["value"] == "9876543210"
        assert "9 8 7 6 5" in fake.calls[-1]["prompt"]
        heard = client.post(
            f"/api/sessions/{session_id}/application/email/heard",
            json={"transcript": "ramesh dot kumar at the rate gmail dot com"},
        )
        assert heard.status_code == 200 and heard.json()["value"] == "ramesh.kumar@gmail.com"
        fixed = client.post(
            f"/api/sessions/{session_id}/application/constitution/heard", json={"transcript": "company"}
        )
        assert fixed.status_code == 404
        view = client.get(f"/api/sessions/{session_id}/application").json()
        mobile = next(f for s in view["sections"] for f in s["fields"] if f["id"] == "mobile")
        assert mobile["state"] == "missing"
