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


def make_client(tmp_path, fake: FakeTranscriber | None) -> TestClient:
    settings = Settings(
        _env_file=None,
        environment="test",
        database_url=f"sqlite:///{tmp_path / 'test.db'}",
        rate_limit_per_minute=1000,
        max_audio_bytes=50_000,
    )
    return TestClient(create_app(settings, speech=SpeechService(fake, max_bytes=50_000, max_seconds=30)))


def upload(client: TestClient, session_id: str, audio: bytes = AUDIO, content_type: str = "audio/webm"):
    return client.post(
        f"/api/sessions/{session_id}/voice",
        files={"audio": ("speech.webm", audio, content_type)},
        data={"language": "hi-Latn"},
    )


def test_status_reports_provider(tmp_path) -> None:
    with make_client(tmp_path, FakeTranscriber()) as client:
        body = client.get("/api/speech/status").json()
    assert body == {
        "available": True,
        "provider": "groq",
        "model": "whisper-large-v3",
        "max_seconds": 30,
        "max_bytes": 50_000,
        "read_aloud_available": False,
        "read_aloud_model": None,
        "read_aloud_languages": [],
        "read_aloud_unlisted": [],
    }


def test_reliable_voice_turn_is_processed(tmp_path) -> None:
    with make_client(tmp_path, FakeTranscriber()) as client:
        session_id = client.post("/api/sessions").json()["id"]
        response = upload(client, session_id)
    assert response.status_code == 200
    body = response.json()
    assert body["needs_confirmation"] is False
    assert body["speech"]["provider"] == "groq"
    assert body["speech"]["estimated_cost_usd"] == pytest.approx(10 / 3600 * 0.111, abs=1e-6)
    turn = body["result"]["turn"]
    assert turn["input_mode"] == "spoken"
    assert turn["speech"]["model"] == "whisper-large-v3"
    facts = {f["name"]: f for f in body["result"]["session"]["facts"]}
    assert facts["state"]["value"] == "Uttar Pradesh"
    assert facts["state"]["source_type"] == "spoken"


def test_unclear_voice_turn_waits_for_confirmation(tmp_path) -> None:
    with make_client(tmp_path, FakeTranscriber(confidence=0.3)) as client:
        session_id = client.post("/api/sessions").json()["id"]
        body = upload(client, session_id).json()
        session = client.get(f"/api/sessions/{session_id}").json()
    assert body["needs_confirmation"] is True
    assert body["reason"] == "low_confidence"
    assert body["result"] is None
    assert session["turns"] == []


def test_no_speech_returns_structured_error(tmp_path) -> None:
    with make_client(tmp_path, FakeTranscriber(text="Thank you for watching.")) as client:
        session_id = client.post("/api/sessions").json()["id"]
        response = upload(client, session_id)
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "speech_no_speech"


def test_unconfigured_speech_returns_503(tmp_path) -> None:
    with make_client(tmp_path, None) as client:
        assert client.get("/api/speech/status").json()["available"] is False
        session_id = client.post("/api/sessions").json()["id"]
        response = upload(client, session_id)
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "speech_unavailable"


def test_unsupported_format_and_unknown_session(tmp_path) -> None:
    fake = FakeTranscriber()
    with make_client(tmp_path, fake) as client:
        session_id = client.post("/api/sessions").json()["id"]
        assert upload(client, session_id, content_type="application/pdf").status_code == 415
        assert upload(client, "missingsession1").status_code == 404
    assert fake.calls == []


def test_oversized_upload_is_rejected_before_transcription(tmp_path) -> None:
    fake = FakeTranscriber()
    with make_client(tmp_path, fake) as client:
        session_id = client.post("/api/sessions").json()["id"]
        response = upload(client, session_id, audio=b"\x00" * 200_000)
    assert response.status_code == 413
    assert fake.calls == []


def speak_client(tmp_path, synthesis) -> TestClient:
    settings = Settings(_env_file=None, environment="test", database_url=f"sqlite:///{tmp_path / 'test.db'}")
    return TestClient(
        create_app(settings, speech=SpeechService(None, max_bytes=50_000, max_seconds=30), synthesis=synthesis)
    )


def test_read_aloud_returns_wav(tmp_path) -> None:
    from app.speech.synthesis import SynthesisService
    from tests.speech_fakes_tts import FakeSynthesizer

    with speak_client(tmp_path, SynthesisService(FakeSynthesizer())) as client:
        status = client.get("/api/speech/status").json()
        response = client.post("/api/speech/speak", json={"text": "உங்கள் வணிகம் எங்கே?", "language": "ta"})
    assert status["read_aloud_available"] is True
    assert "ta" in status["read_aloud_languages"] and status["read_aloud_unlisted"] == ["ur"]
    assert response.status_code == 200
    assert response.headers["content-type"] == "audio/wav"
    assert response.content[:4] == b"RIFF"


def test_read_aloud_unavailable_without_key(tmp_path) -> None:
    from app.speech.synthesis import SynthesisService

    with speak_client(tmp_path, SynthesisService(None)) as client:
        response = client.post("/api/speech/speak", json={"text": "hello", "language": "en"})
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "tts_unavailable"
