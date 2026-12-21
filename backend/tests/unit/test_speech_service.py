from __future__ import annotations

import asyncio
from datetime import timedelta

import pytest

from app.schemas.conversation import InputMode, SpeechMeta
from app.services.conversation_service import ConversationService
from app.services.session_store import SessionStore
from app.speech import SpeechError, SpeechService
from app.speech.service import estimate_cost_usd
from app.speech.vocabulary import domain_prompt, is_hallucination, whisper_language
from tests.conftest import AS_OF
from tests.speech_fakes import AUDIO, FakeTranscriber


def run(coro):
    return asyncio.run(coro)


def service(fake: FakeTranscriber | None) -> SpeechService:
    return SpeechService(fake, max_bytes=100_000, max_seconds=30)


def test_reliable_transcript_needs_no_confirmation() -> None:
    fake = FakeTranscriber()
    result = run(service(fake).transcribe(AUDIO, "audio/webm;codecs=opus", "hi-Latn"))
    assert result.needs_confirmation is False
    assert result.reason is None
    assert fake.calls[0]["content_type"] == "audio/webm"
    assert fake.calls[0]["filename"] == "speech.webm"
    assert fake.calls[0]["language"] is None
    assert "peetal" in fake.calls[0]["prompt"]


def test_low_confidence_asks_for_confirmation() -> None:
    result = run(service(FakeTranscriber(confidence=0.4)).transcribe(AUDIO, "audio/webm", "hi"))
    assert result.needs_confirmation is True
    assert result.reason == "low_confidence"


def test_possible_silence_asks_for_confirmation() -> None:
    result = run(service(FakeTranscriber(no_speech_probability=0.8)).transcribe(AUDIO, "audio/webm", "hi"))
    assert result.reason == "possible_silence"


@pytest.mark.parametrize("text", ["", "Thank you for watching.", "धन्यवाद", "  you "])
def test_empty_or_hallucinated_text_is_no_speech(text: str) -> None:
    with pytest.raises(SpeechError) as error:
        run(service(FakeTranscriber(text=text)).transcribe(AUDIO, "audio/webm", "hi"))
    assert error.value.code == "speech_no_speech"


@pytest.mark.parametrize(
    ("audio", "content_type", "code"),
    [
        (AUDIO, "application/pdf", "speech_bad_format"),
        (b"\x00" * 10, "audio/webm", "speech_no_speech"),
        (b"\x00" * 200_000, "audio/webm", "speech_too_large"),
    ],
)
def test_invalid_uploads_are_rejected(audio: bytes, content_type: str, code: str) -> None:
    fake = FakeTranscriber()
    with pytest.raises(SpeechError) as error:
        run(service(fake).transcribe(audio, content_type, "hi"))
    assert error.value.code == code
    assert fake.calls == []


def test_overlong_recording_is_rejected() -> None:
    with pytest.raises(SpeechError) as error:
        run(service(FakeTranscriber(duration_seconds=45)).transcribe(AUDIO, "audio/webm", "hi"))
    assert error.value.code == "speech_too_large"


def test_unconfigured_service_reports_unavailable() -> None:
    speech = service(None)
    assert speech.available is False
    with pytest.raises(SpeechError) as error:
        run(speech.transcribe(AUDIO, "audio/webm", "hi"))
    assert error.value.code == "speech_unavailable"


def test_cost_estimate_uses_minimum_billing() -> None:
    assert estimate_cost_usd("groq", "whisper-large-v3", 5.0) == round(10 / 3600 * 0.111, 6)
    assert estimate_cost_usd("groq", "whisper-large-v3", 36.0) == round(36 / 3600 * 0.111, 6)
    assert estimate_cost_usd("groq", "whisper-large-v3-turbo", 3600.0) == 0.04
    assert estimate_cost_usd("faster-whisper", "small", 5.0) == 0.0
    assert estimate_cost_usd("groq", "unknown-model", 5.0) is None


def test_language_and_prompt_mapping() -> None:
    assert whisper_language("hi") == "hi"
    assert whisper_language("hi-Latn") is None
    assert whisper_language("ta") == "ta"
    assert whisper_language("xx") is None
    assert "पीतल" in domain_prompt("hi")
    assert "peetal" in domain_prompt("en")
    assert "HSN" in domain_prompt("bn")
    assert is_hallucination("Thanks for watching!")
    assert not is_hallucination("Turnover 15 lakh hai")


def test_provider_selection_without_credentials() -> None:
    config = pytest.importorskip("app.core.config")
    from app.speech.service import build_transcriber

    Settings = config.Settings
    assert build_transcriber(Settings(_env_file=None, stt_provider="none", groq_api_key="x")) is None
    assert build_transcriber(Settings(_env_file=None, stt_provider="groq")) is None


def test_provider_selection_with_groq_key() -> None:
    pytest.importorskip("httpx")
    config = pytest.importorskip("app.core.config")
    from app.speech.service import build_transcriber

    Settings = config.Settings
    transcriber = build_transcriber(
        Settings(_env_file=None, groq_api_key="test-key", stt_model="whisper-large-v3-turbo")
    )
    assert transcriber is not None
    assert transcriber.provider == "groq"
    assert transcriber.model == "whisper-large-v3-turbo"


def test_bhashini_comes_first_with_groq_as_fallback() -> None:
    pytest.importorskip("httpx")
    config = pytest.importorskip("app.core.config")
    from app.speech.service import build_bhashini_client, build_transcriber
    from app.speech.synthesis import build_synthesis_service

    Settings = config.Settings
    settings = Settings(
        _env_file=None,
        groq_api_key="groq-key",
        gemini_api_key="gemini-key",
        bhashini_user_id="user",
        bhashini_api_key="ulca",
    )
    assert settings.integrations()["bhashini"] is True
    client = build_bhashini_client(settings)
    transcriber = build_transcriber(settings, client)
    assert transcriber is not None and transcriber.provider == "bhashini+groq"
    synthesis = build_synthesis_service(settings, client)
    assert synthesis.model == "bhashini-tts+gemini-3.8-flash-lite-tts"
    only = Settings(_env_file=None, bhashini_inference_key="key", stt_provider="bhashini")
    assert build_transcriber(only).provider == "bhashini"
    off = Settings(_env_file=None, bhashini_inference_key="key", bhashini_enabled=False)
    assert build_bhashini_client(off) is None and off.integrations()["bhashini"] is False
    assert "ulca" not in repr(settings) and "groq-key" not in repr(settings)


def test_postgres_urls_use_the_installed_driver() -> None:
    config = pytest.importorskip("app.core.config")
    Settings = config.Settings
    for raw in ("postgresql://u:p@host:5432/postgres", "postgres://u:p@host:5432/postgres"):
        assert Settings(_env_file=None, database_url=raw).database_url == "postgresql+psycopg://u:p@host:5432/postgres"
    kept = "postgresql+psycopg://u:p@host/db"
    assert Settings(_env_file=None, database_url=kept).database_url == kept
    assert Settings(_env_file=None, database_url="sqlite:///x.db").database_url == "sqlite:///x.db"


def test_speech_confidence_caps_fact_confidence(rulebook) -> None:
    conversations = ConversationService(
        rulebook, SessionStore(ttl=timedelta(minutes=5), max_sessions=2), today=lambda: AS_OF
    )
    session_id = conversations.start().id
    meta = SpeechMeta(provider="groq", model="whisper-large-v3", confidence=0.5, latency_ms=300)
    response = conversations.send_message(session_id, "Turnover 15 lakh hai", InputMode.SPOKEN, meta)
    captured = response.turn.captured[0]
    assert captured.confidence == 0.5
    assert captured.status.value == "uncertain"
    assert response.turn.speech == meta


def test_prompt_follows_the_question_being_asked() -> None:
    assert "Assam. West Bengal" in domain_prompt("hi-Latn", "state")
    assert "असम। पश्चिम बंगाल" in domain_prompt("hi", "inter_state_destinations")
    assert "Moradabad" not in domain_prompt("en", "state")
    assert "lakh" in domain_prompt("hi-Latn", "annual_turnover")
    assert domain_prompt("hi", "ecommerce_sales").startswith("हाँ")
    assert domain_prompt("ta", "ecommerce_sales") == domain_prompt("ta")
    assert "Moradabad" in domain_prompt("hi-Latn", None)


def test_service_sends_the_question_prompt() -> None:
    fake = FakeTranscriber(text="Assam")
    run(service(fake).transcribe(AUDIO, "audio/webm", "hi-Latn", "state"))
    assert fake.calls[0]["prompt"].startswith("Uttar Pradesh. Rajasthan")
