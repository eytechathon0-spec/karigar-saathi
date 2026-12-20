from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Protocol


class LlmError(Exception):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass(frozen=True)
class LlmResponse:
    data: dict[str, Any]
    model: str
    latency_ms: int
    input_tokens: int | None
    output_tokens: int | None


class JsonModel(Protocol):
    model: str

    def generate_json(self, system: str, prompt: str, schema: dict[str, Any]) -> LlmResponse: ...
