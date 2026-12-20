from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from app.understanding import LlmError, LlmResponse


@dataclass
class FakeModel:
    answer: dict[str, Any] = field(default_factory=lambda: {"facts": [], "unknown": []})
    error: str | None = None
    model: str = "gemini-test"
    calls: list[dict[str, Any]] = field(default_factory=list)

    def generate_json(self, system: str, prompt: str, schema: dict[str, Any]) -> LlmResponse:
        self.calls.append({"system": system, "prompt": prompt, "schema": schema})
        if self.error:
            raise LlmError(self.error, "fake failure")
        return LlmResponse(self.answer, self.model, 640, 420, 60)


def fact(name: str, value: str, evidence: str, confidence: float = 0.9) -> dict[str, Any]:
    return {"fact": name, "value": value, "evidence": evidence, "confidence": confidence}
