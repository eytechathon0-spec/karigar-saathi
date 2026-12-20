from __future__ import annotations

import json

import pytest

from app.understanding import LlmError

httpx = pytest.importorskip("httpx")
gemini = pytest.importorskip("app.understanding.gemini")

SCHEMA = {"type": "OBJECT", "properties": {"facts": {"type": "ARRAY"}}}


def client(handler):
    return gemini.GeminiClient("key-123", model="gemini-3.6-flash", transport=httpx.MockTransport(handler))


def test_request_and_response() -> None:
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["url"] = str(request.url)
        seen["key"] = request.headers["x-goog-api-key"]
        seen["body"] = json.loads(request.read())
        return httpx.Response(
            200,
            json={
                "candidates": [{"content": {"parts": [{"text": '{"facts": [], "unknown": []}'}]}}],
                "usageMetadata": {"promptTokenCount": 300, "candidatesTokenCount": 12},
            },
        )

    response = client(handler).generate_json("system", "prompt", SCHEMA)
    assert response.data == {"facts": [], "unknown": []}
    assert (response.input_tokens, response.output_tokens) == (300, 12)
    assert seen["url"].endswith("/models/gemini-3.6-flash:generateContent")
    assert seen["key"] == "key-123"
    config = seen["body"]["generationConfig"]
    assert config["responseMimeType"] == "application/json"
    assert config["responseSchema"] == SCHEMA
    assert config["temperature"] == 0
    assert seen["body"]["systemInstruction"]["parts"][0]["text"] == "system"


@pytest.mark.parametrize(
    ("status", "code"), [(401, "llm_auth"), (403, "llm_auth"), (429, "llm_rate_limited"), (500, "llm_failed")]
)
def test_errors(status: int, code: str) -> None:
    with pytest.raises(LlmError) as error:
        client(lambda request: httpx.Response(status, json={})).generate_json("s", "p", SCHEMA)
    assert error.value.code == code


def test_unreadable_answer() -> None:
    bad = {"candidates": [{"content": {"parts": [{"text": "not json"}]}}]}
    with pytest.raises(LlmError) as error:
        client(lambda request: httpx.Response(200, json=bad)).generate_json("s", "p", SCHEMA)
    assert error.value.code == "llm_bad_response"


def test_timeout() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("slow", request=request)

    with pytest.raises(LlmError) as error:
        client(handler).generate_json("s", "p", SCHEMA)
    assert error.value.code == "llm_timeout"
