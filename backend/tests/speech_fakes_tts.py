from __future__ import annotations

from app.speech.synthesis import SynthesisError, SynthesizedAudio, wav_from_pcm

PCM = b"\x00\x01" * 2400


class FakeSynthesizer:
    provider = "gemini"

    def __init__(self, model: str = "gemini-3.8-flash-lite-tts", error: SynthesisError | None = None) -> None:
        self.model = model
        self.voice = "Kore"
        self.error = error
        self.calls: list[str] = []

    async def synthesize(self, text: str, language: str = "en") -> SynthesizedAudio:
        self.calls.append(text)
        if self.error is not None:
            raise self.error
        return SynthesizedAudio(wav_from_pcm(PCM), "audio/wav", self.model, self.voice, 120)
