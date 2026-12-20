from __future__ import annotations

import argparse
import asyncio
import os
import shutil
import statistics
import subprocess
import sys
import tempfile
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any

import yaml

from app.speech.base import SpeechError, Transcriber
from app.speech.service import EXTENSIONS, estimate_cost_usd
from app.speech.vocabulary import domain_prompt, whisper_language
from evaluation.metrics import Scoreboard, char_error_rate, word_error_rate
from evaluation.run_extraction_eval import SCORED, SystemExtractor

HERE = Path(__file__).resolve().parent
CONTENT_TYPES = {extension: kind for kind, extension in EXTENSIONS.items() if kind.startswith("audio/")}


@dataclass(frozen=True)
class Configuration:
    label: str
    model: str
    use_prompt: bool


@dataclass
class ClipResult:
    clip_id: str
    condition: str
    language: str
    reference: str
    hypothesis: str = ""
    wer: float | None = None
    cer: float | None = None
    latency_ms: int | None = None
    duration_seconds: float | None = None
    cost_usd: float | None = None
    confidence: float | None = None
    error: str | None = None
    fact_problems: list[str] = field(default_factory=list)


@dataclass
class ConfigurationReport:
    configuration: Configuration
    clips: list[ClipResult]
    facts: Scoreboard


def add_noise(source: Path, amplitude: float) -> Path:
    if shutil.which("ffmpeg") is None:
        raise RuntimeError("ffmpeg is required for --noise")
    descriptor, name = tempfile.mkstemp(suffix=".wav")
    os.close(descriptor)
    subprocess.run(
        [
            "ffmpeg",
            "-loglevel",
            "error",
            "-y",
            "-i",
            str(source),
            "-filter_complex",
            f"anoisesrc=color=pink:amplitude={amplitude}:sample_rate=16000[n];"
            "[0:a]aresample=16000,aformat=channel_layouts=mono[a];[a][n]amix=inputs=2:duration=first:normalize=0",
            "-ac",
            "1",
            name,
        ],
        check=True,
    )
    return Path(name)


async def evaluate_configuration(
    clips: list[dict[str, Any]],
    audio_dir: Path,
    transcriber: Transcriber,
    configuration: Configuration,
    noise: float | None,
) -> ConfigurationReport:
    extractor = SystemExtractor()
    facts = Scoreboard()
    results = []
    for clip in clips:
        path = audio_dir / clip["file"]
        language = clip.get("language", "hi")
        result = ClipResult(
            clip_id=str(clip["id"]),
            condition=clip.get("condition", "unspecified") + ("+pink_noise" if noise else ""),
            language=language,
            reference=str(clip["reference"]),
        )
        source = add_noise(path, noise) if noise else path
        try:
            audio = source.read_bytes()
            transcript = await transcriber.transcribe(
                audio,
                filename=source.name,
                content_type=CONTENT_TYPES.get(source.suffix.lower(), "audio/webm"),
                language=whisper_language(language),
                prompt=domain_prompt(language) if configuration.use_prompt else "",
            )
        except (SpeechError, OSError) as exc:
            result.error = getattr(exc, "message", str(exc))
            results.append(result)
            facts.add(clip.get("expect") or {}, {})
            continue
        finally:
            if noise and source != path:
                source.unlink(missing_ok=True)
        result.hypothesis = transcript.text
        result.wer = word_error_rate(result.reference, transcript.text)
        result.cer = char_error_rate(result.reference, transcript.text)
        result.latency_ms = transcript.latency_ms
        result.duration_seconds = transcript.duration_seconds
        result.confidence = transcript.confidence
        result.cost_usd = estimate_cost_usd(transcript.provider, configuration.model, transcript.duration_seconds)
        predicted = {
            k: v
            for k, v in extractor.extract(
                transcript.text, clip.get("expected_question"), clip.get("known_state")
            ).items()
            if k in SCORED
        }
        result.fact_problems = facts.add(clip.get("expect") or {}, predicted)
        results.append(result)
    return ConfigurationReport(configuration, results, facts)


def mean(values: list[float]) -> float | None:
    return statistics.fmean(values) if values else None


def percentile(values: list[float], fraction: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, round(fraction * (len(ordered) - 1)))]


def fmt(value: float | None, unit: str = "", scale: float = 1.0, digits: int = 1) -> str:
    return "n/a" if value is None else f"{value * scale:.{digits}f}{unit}"


def render(reports: list[ConfigurationReport], manifest: Path, noise: float | None) -> str:
    lines = [
        "# Speech recognition evaluation",
        "",
        f"Generated {date.today().isoformat()} from `{manifest.name}`"
        + (f" with added pink noise (amplitude {noise})." if noise else "."),
        "WER and CER are computed after lower-casing and removing punctuation. Fact accuracy runs the",
        "assistant's extractor on each transcript and compares it with the expected facts.",
        "",
        "## Summary",
        "",
        "| Configuration | Clips | Failed | Mean WER | Mean CER | Fact F1 | Latency p50 | Latency p95 | Cost/clip |",
        "| --- | --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for report in reports:
        ok = [c for c in report.clips if c.error is None]
        latencies = [float(c.latency_ms) for c in ok if c.latency_ms is not None]
        costs = [c.cost_usd for c in ok if c.cost_usd is not None]
        lines.append(
            f"| {report.configuration.label} | {len(report.clips)} | {len(report.clips) - len(ok)} | "
            f"{fmt(mean([c.wer for c in ok if c.wer is not None]), '%', 100)} | "
            f"{fmt(mean([c.cer for c in ok if c.cer is not None]), '%', 100)} | "
            f"{fmt(report.facts.micro.f1, '%', 100)} | {fmt(percentile(latencies, 0.5), ' ms', digits=0)} | "
            f"{fmt(percentile(latencies, 0.95), ' ms', digits=0)} | {fmt(mean(costs), '', 1, 6)} USD |"
        )
    primary = reports[0]
    conditions = sorted({c.condition for c in primary.clips})
    lines += [
        "",
        f"## {primary.configuration.label} by condition",
        "",
        "| Condition | Clips | Mean WER |",
        "| --- | --- | --- |",
    ]
    for condition in conditions:
        group = [c for c in primary.clips if c.condition == condition and c.wer is not None]
        lines.append(f"| {condition} | {len(group)} | {fmt(mean([c.wer for c in group]), '%', 100)} |")
    lines += [
        "",
        f"## {primary.configuration.label} clip details",
        "",
        "| Clip | Condition | WER | Hypothesis | Problems |",
        "| --- | --- | --- | --- | --- |",
    ]
    for clip in primary.clips:
        problems = clip.error or "; ".join(clip.fact_problems) or ""
        hypothesis = clip.hypothesis.replace("|", "/")
        lines.append(f"| {clip.clip_id} | {clip.condition} | {fmt(clip.wer, '%', 100)} | {hypothesis} | {problems} |")
    lines += [
        "",
        "## Notes",
        "",
        "- Cost uses Groq's published price per hour of audio with its 10-second minimum per request.",
        "- Latency is measured from this machine and includes the network round trip.",
        "- Clips are DEMO DATA recorded by the team; speakers and conditions are listed in the manifest.",
    ]
    return "\n".join(lines) + "\n"


def default_factory(settings: Any) -> Callable[[Configuration], Transcriber]:
    from app.speech.groq import GroqTranscriber
    from app.speech.local import FasterWhisperTranscriber, faster_whisper_installed

    if settings.groq_api_key is not None:
        key = settings.groq_api_key.get_secret_value()
        return lambda configuration: GroqTranscriber(key, model=configuration.model)
    if faster_whisper_installed():
        return lambda configuration: FasterWhisperTranscriber(configuration.model)
    raise RuntimeError("Set KS_GROQ_API_KEY in backend/.env or install requirements-voice-local.txt")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Measure speech recognition on recorded clips.")
    parser.add_argument("--manifest", type=Path, default=HERE / "audio" / "manifest.yaml")
    parser.add_argument("--models", default="whisper-large-v3,whisper-large-v3-turbo")
    parser.add_argument("--no-ablation", action="store_true", help="Skip the run without the domain prompt")
    parser.add_argument("--noise", type=float, default=None, help="Mix pink noise at this amplitude, for example 0.03")
    parser.add_argument("--report", type=Path, default=HERE / "reports" / "asr_report.md")
    args = parser.parse_args(argv)
    if not args.manifest.exists():
        sys.stderr.write(f"Manifest not found: {args.manifest}. Copy asr_manifest.example.yaml and add recordings.\n")
        return 2
    from app.core.config import get_settings

    factory = default_factory(get_settings())
    clips = yaml.safe_load(args.manifest.read_text(encoding="utf-8"))["clips"]
    models = [m.strip() for m in args.models.split(",") if m.strip()]
    configurations = [Configuration(f"{models[0]} + domain prompt", models[0], True)]
    if not args.no_ablation:
        configurations.append(Configuration(f"{models[0]} without prompt", models[0], False))
    configurations += [Configuration(f"{m} + domain prompt", m, True) for m in models[1:]]
    reports = [
        asyncio.run(evaluate_configuration(clips, args.manifest.parent, factory(c), c, args.noise))
        for c in configurations
    ]
    report = render(reports, args.manifest, args.noise)
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(report, encoding="utf-8")
    sys.stdout.write(report)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
