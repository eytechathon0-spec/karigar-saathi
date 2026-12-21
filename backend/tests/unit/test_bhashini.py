from __future__ import annotations

import asyncio
import base64
import json

import pytest

pytest.importorskip("httpx")

import httpx

from app.speech.base import SpeechError, Transcript
from app.speech.bhashini import (
    CONFIG_URL,
    INFERENCE_URL,
    BhashiniClient,
    BhashiniSynthesizer,
    BhashiniTranscriber,
    wav_sampling_rate,
)
from app.speech.service import ChainedTranscriber
from app.speech.synthesis import ChainedSynthesizer, SynthesisError, wav_from_pcm
from tests.speech_fakes_tts import FakeSynthesizer

WAV = wav_from_pcm(b"\x00\x01" * 16000, rate=16000)
CALLBACK = "https://dhruva.example/services/inference/pipeline"


def config_response(task: str, language: str, service: str) -> dict:
    return {
        "pipelineResponseConfig": [
            {"taskType": task, "config": [{"serviceId": service, "language": {"sourceLanguage": language}}]}
        ],
        "pipelineInferenceAPIEndPoint": {
            "callbackUrl": CALLBACK,
            "inferenceApiKey": {"name": "Authorization", "value": "inference-from-config"},
        },
    }


class Recorder:
    def __init__(self, routes) -> None:
        self.routes = routes
        self.requests: list[tuple[str, dict, dict]] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content or b"{}")
        self.requests.append((str(request.url), dict(request.headers), body))
        return self.routes(str(request.url), body)


def ulca_client(recorder: Recorder) -> BhashiniClient:
    return BhashiniClient(
        user_id="user-1",
        ulca_api_key="ulca-1",
        inference_key=None,
        transport=httpx.MockTransport(recorder),
    )


def run(coro):
    return asyncio.run(coro)


def test_needs_credentials() -> None:
    with pytest.raises(ValueError):
        BhashiniClient(user_id="u", ulca_api_key=None, inference_key=None)


def test_wav_sampling_rate() -> None:
    assert wav_sampling_rate(WAV) == 16000
    assert wav_sampling_rate(wav_from_pcm(b"\x00" * 10, rate=8000)) == 8000
    assert wav_sampling_rate(b"not a wav") == 16000


def test_asr_uses_the_pipeline_config_then_computes() -> None:
    def routes(url: str, body: dict) -> httpx.Response:
        if url == CONFIG_URL:
            return httpx.Response(200, json=config_response("asr", "hi", "asr-hi-service"))
        return httpx.Response(200, json={"pipelineResponse": [{"taskType": "asr", "output": [{"source": "आसाम"}]}]})

    recorder = Recorder(routes)
    transcriber = BhashiniTranscriber(ulca_client(recorder))
    first = run(transcriber.transcribe(WAV, filename="a.wav", content_type="audio/wav", language="hi", prompt=""))
    second = run(transcriber.transcribe(WAV, filename="a.wav", content_type="audio/wav", language="hi", prompt=""))
    assert first.text == "आसाम" and second.text == "आसाम"
    assert first.provider == "bhashini" and first.confidence is None
    assert first.duration_seconds == pytest.approx(1.0, abs=0.01)
    urls = [item[0] for item in recorder.requests]
    assert urls == [CONFIG_URL, CALLBACK, CALLBACK]
    config_headers = recorder.requests[0][1]
    assert config_headers["userid"] == "user-1" and config_headers["ulcaapikey"] == "ulca-1"
    assert recorder.requests[0][2]["pipelineRequestConfig"]["pipelineId"] == "64392f96daac500b55c543cd"
    _, headers, body = recorder.requests[1]
    assert headers["authorization"] == "inference-from-config"
    task = body["pipelineTasks"][0]
    assert task["taskType"] == "asr" and task["config"]["serviceId"] == "asr-hi-service"
    assert task["config"]["language"] == {"sourceLanguage": "hi"}
    assert task["config"]["audioFormat"] == "wav" and task["config"]["samplingRate"] == 16000
    assert base64.b64decode(body["inputData"]["audio"][0]["audioContent"]) == WAV


def test_inference_key_alone_uses_known_services() -> None:
    def routes(url: str, body: dict) -> httpx.Response:
        return httpx.Response(200, json={"pipelineResponse": [{"output": [{"source": "পশ্চিমবঙ্গ"}]}]})

    recorder = Recorder(routes)
    client = BhashiniClient(
        user_id=None, ulca_api_key=None, inference_key="key-9", transport=httpx.MockTransport(recorder)
    )
    result = run(
        BhashiniTranscriber(client).transcribe(
            WAV, filename="a.wav", content_type="audio/wav", language="bn", prompt=""
        )
    )
    assert result.text == "পশ্চিমবঙ্গ"
    url, headers, body = recorder.requests[0]
    assert url == INFERENCE_URL and headers["authorization"] == "key-9"
    assert body["pipelineTasks"][0]["config"]["serviceId"].startswith("ai4bharat/")


def test_asr_refuses_formats_and_languages_it_cannot_take() -> None:
    transcriber = BhashiniTranscriber(
        BhashiniClient(user_id=None, ulca_api_key=None, inference_key="k", transport=httpx.MockTransport(print))
    )
    assert transcriber.supports("hi", "audio/wav") and not transcriber.supports("hi", "audio/webm")
    assert not transcriber.supports(None, "audio/wav") and not transcriber.supports("en", "audio/wav")
    with pytest.raises(SpeechError) as caught:
        run(transcriber.transcribe(b"x", filename="a.webm", content_type="audio/webm", language="hi", prompt=""))
    assert caught.value.code == "speech_bad_format"


def test_errors_map_to_speech_errors_and_clear_the_route() -> None:
    calls = {"compute": 0}

    def routes(url: str, body: dict) -> httpx.Response:
        if url == CONFIG_URL:
            return httpx.Response(200, json=config_response("asr", "ta", "asr-ta"))
        calls["compute"] += 1
        return httpx.Response(401, json={})

    client = ulca_client(Recorder(routes))
    transcriber = BhashiniTranscriber(client)
    with pytest.raises(SpeechError) as caught:
        run(transcriber.transcribe(WAV, filename="a.wav", content_type="audio/wav", language="ta", prompt=""))
    assert caught.value.code == "speech_auth"
    assert ("asr", "ta") not in client._routes


def test_missing_language_in_config_is_reported() -> None:
    def routes(url: str, body: dict) -> httpx.Response:
        return httpx.Response(200, json=config_response("asr", "hi", "asr-hi"))

    transcriber = BhashiniTranscriber(ulca_client(Recorder(routes)))
    with pytest.raises(SpeechError) as caught:
        run(transcriber.transcribe(WAV, filename="a.wav", content_type="audio/wav", language="ur", prompt=""))
    assert caught.value.code == "speech_language"


def test_tts_returns_wav() -> None:
    pcm = b"\x00\x02" * 500

    def routes(url: str, body: dict) -> httpx.Response:
        if url == CONFIG_URL:
            return httpx.Response(200, json=config_response("tts", "mr", "tts-mr"))
        clip = base64.b64encode(pcm).decode()
        return httpx.Response(200, json={"pipelineResponse": [{"audio": [{"audioContent": clip}]}]})

    recorder = Recorder(routes)
    audio = run(BhashiniSynthesizer(ulca_client(recorder)).synthesize("नमस्कार", "mr"))
    assert audio.audio[:4] == b"RIFF" and audio.content_type == "audio/wav" and audio.model == "bhashini-tts"
    task = recorder.requests[1][2]["pipelineTasks"][0]
    assert task["taskType"] == "tts" and task["config"]["gender"] == "female"
    assert recorder.requests[1][2]["inputData"]["input"] == [{"source": "नमस्कार"}]


def test_tts_errors() -> None:
    def routes(url: str, body: dict) -> httpx.Response:
        if url == CONFIG_URL:
            return httpx.Response(200, json=config_response("tts", "hi", "tts-hi"))
        return httpx.Response(200, json={"pipelineResponse": [{"audio": []}]})

    with pytest.raises(SynthesisError) as caught:
        run(BhashiniSynthesizer(ulca_client(Recorder(routes))).synthesize("नमस्ते", "hi"))
    assert caught.value.code == "tts_bad_response"


class StubTranscriber:
    def __init__(self, provider: str, *, error: SpeechError | None = None, languages=None) -> None:
        self.provider = provider
        self.model = provider
        self.error = error
        self.languages = languages
        self.calls = 0

    def supports(self, language, content_type) -> bool:
        return self.languages is None or language in self.languages

    async def transcribe(self, audio, *, filename, content_type, language, prompt) -> Transcript:
        self.calls += 1
        if self.error:
            raise self.error
        return Transcript("ok", language, 0.9, 0.0, 1.0, self.provider, self.model, 5)


def test_chain_falls_back_and_skips_unsupported_languages() -> None:
    broken = StubTranscriber("bhashini", error=SpeechError("down", code="speech_unreachable"), languages={"hi"})
    groq = StubTranscriber("groq")
    chain = ChainedTranscriber([broken, groq])
    assert chain.provider == "bhashini+groq"
    result = run(chain.transcribe(WAV, filename="a", content_type="audio/wav", language="hi", prompt=""))
    assert result.provider == "groq" and broken.calls == 1
    result = run(chain.transcribe(WAV, filename="a", content_type="audio/wav", language=None, prompt=""))
    assert result.provider == "groq" and broken.calls == 1


def test_chain_does_not_retry_silence() -> None:
    silent = StubTranscriber("bhashini", error=SpeechError("quiet", code="speech_no_speech"))
    groq = StubTranscriber("groq")
    with pytest.raises(SpeechError):
        run(
            ChainedTranscriber([silent, groq]).transcribe(
                WAV, filename="a", content_type="audio/wav", language="hi", prompt=""
            )
        )
    assert groq.calls == 0


def test_synthesis_chain_prefers_bhashini_for_indian_languages() -> None:
    class Failing:
        provider = "bhashini"
        model = "bhashini-tts"
        voice = "female"

        def supports(self, language: str) -> bool:
            return language in {"hi", "ta"}

        async def synthesize(self, text: str, language: str = "hi"):
            raise SynthesisError("down", code="tts_unreachable")

    gemini = FakeSynthesizer()
    gemini.supports = lambda language: True
    chain = ChainedSynthesizer([Failing(), gemini])
    assert chain.supports("ta") and chain.model == "bhashini-tts+gemini-3.8-flash-lite-tts"
    audio = run(chain.synthesize("வணக்கம்", "ta"))
    assert audio.model == "gemini-3.8-flash-lite-tts" and gemini.calls == ["வணக்கம்"]
