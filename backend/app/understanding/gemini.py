from __future__ import annotations

import json
import time
from typing import Any

import httpx

from app.understanding.base import LlmError, LlmResponse

GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"


class GeminiClient:
    def __init__(
        self,
        api_key: str,
        *,
        model: str = "gemini-3.6-flash",
        timeout_seconds: float = 12.0,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self.model = model
        self._api_key = api_key
        self._timeout = timeout_seconds
        self._transport = transport

    def generate_json(self, system: str, prompt: str, schema: dict[str, Any]) -> LlmResponse:
        body = {
            "systemInstruction": {"parts": [{"text": system}]},
            "contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": {
                "temperature": 0,
                "responseMimeType": "application/json",
                "responseSchema": schema,
            },
        }
        started = time.perf_counter()
        try:
            with httpx.Client(timeout=self._timeout, transport=self._transport) as client:
                response = client.post(
                    GEMINI_URL.format(model=self.model),
                    headers={"x-goog-api-key": self._api_key, "Content-Type": "application/json"},
                    json=body,
                )
        except httpx.TimeoutException as exc:
            raise LlmError("llm_timeout", "The language model timed out.") from exc
        except httpx.HTTPError as exc:
            raise LlmError("llm_unreachable", "The language model could not be reached.") from exc
        latency_ms = int((time.perf_counter() - started) * 1000)
        if response.status_code in (401, 403):
            raise LlmError("llm_auth", "The language model rejected the API key.")
        if response.status_code == 429:
            raise LlmError("llm_rate_limited", "The language model is busy.")
        if response.status_code >= 400:
            raise LlmError("llm_failed", f"The language model returned an error ({response.status_code}).")
        try:
            payload = response.json()
            candidate = payload["candidates"][0]
            text = "".join(part.get("text", "") for part in candidate["content"]["parts"])
            data = json.loads(text)
        except (ValueError, KeyError, IndexError, TypeError) as exc:
            raise LlmError("llm_bad_response", "The language model returned an unreadable answer.") from exc
        if not isinstance(data, dict):
            raise LlmError("llm_bad_response", "The language model returned an unreadable answer.")
        usage = payload.get("usageMetadata") or {}
        return LlmResponse(
            data=data,
            model=self.model,
            latency_ms=latency_ms,
            input_tokens=usage.get("promptTokenCount"),
            output_tokens=usage.get("candidatesTokenCount"),
        )
