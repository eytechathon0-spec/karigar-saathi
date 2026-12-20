from __future__ import annotations

import importlib.util
import math
import os
import tempfile
import threading
import time
from typing import Any

from starlette.concurrency import run_in_threadpool

from app.speech.base import SpeechError, Transcript


def faster_whisper_installed() -> bool:
    return importlib.util.find_spec("faster_whisper") is not None


class FasterWhisperTranscriber:
    provider = "faster-whisper"

    def __init__(self, model: str = "small", *, compute_type: str = "int8", device: str = "cpu") -> None:
        self.model = model
        self._compute_type = compute_type
        self._device = device
        self._engine: Any = None
        self._lock = threading.Lock()

    def _load(self) -> Any:
        with self._lock:
            if self._engine is None:
                from faster_whisper import WhisperModel

                self._engine = WhisperModel(self.model, device=self._device, compute_type=self._compute_type)
            return self._engine

    def _run(self, audio: bytes, suffix: str, language: str | None, prompt: str) -> tuple[str, Any, list[Any]]:
        engine = self._load()
        handle, path = tempfile.mkstemp(suffix=suffix)
        try:
            with os.fdopen(handle, "wb") as file:
                file.write(audio)
            segments, info = engine.transcribe(
                path,
                language=language,
                initial_prompt=prompt,
                beam_size=5,
                temperature=0.0,
                vad_filter=True,
            )
            collected = list(segments)
        finally:
            os.unlink(path)
        text = " ".join(segment.text.strip() for segment in collected).strip()
        return text, info, collected

    async def transcribe(
        self,
        audio: bytes,
        *,
        filename: str,
        content_type: str,
        language: str | None,
        prompt: str,
    ) -> Transcript:
        suffix = os.path.splitext(filename)[1] or ".webm"
        started = time.perf_counter()
        try:
            text, info, segments = await run_in_threadpool(self._run, audio, suffix, language, prompt)
        except Exception as exc:
            raise SpeechError("Local speech recognition failed.", code="speech_failed") from exc
        weighted = sum(s.avg_logprob * max(s.end - s.start, 0.01) for s in segments)
        total = sum(max(s.end - s.start, 0.01) for s in segments)
        return Transcript(
            text=text,
            language=getattr(info, "language", None),
            confidence=None if total == 0 else max(0.0, min(1.0, math.exp(weighted / total))),
            no_speech_probability=max((s.no_speech_prob for s in segments), default=None),
            duration_seconds=getattr(info, "duration", None),
            provider=self.provider,
            model=self.model,
            latency_ms=int((time.perf_counter() - started) * 1000),
        )
