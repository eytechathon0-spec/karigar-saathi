from __future__ import annotations

import argparse
import sys
import time
from datetime import date
from pathlib import Path
from typing import Any

import yaml

from app.domain.catalog import FactName
from app.engine import get_rulebook
from app.extraction import KnownFacts, RuleBasedExtractor
from evaluation.baseline import KeywordBaseline
from evaluation.metrics import UNKNOWN, Scoreboard

HERE = Path(__file__).resolve().parent
SETS = {
    "development": ("extraction_cases.yaml", "extraction_development.md"),
    "heldout": ("heldout_cases.yaml", "extraction_heldout.md"),
    "multilingual": ("multilingual_cases.yaml", "extraction_multilingual.md"),
}
SCORED = {
    "state",
    "annual_turnover",
    "manufacturing_method",
    "handmade_percentage",
    "inter_state_sales",
    "ecommerce_sales",
    "supply_category",
    "pan_available",
    "aadhaar_available",
    "existing_gst_registration",
    "hsn_code",
}


class SystemExtractor:
    name = "Karigar Saathi extractor"

    def __init__(self) -> None:
        self._extractor = RuleBasedExtractor(get_rulebook())

    def extract(
        self,
        text: str,
        expected_question: str | None = None,
        known_state: str | None = None,
        language: str | None = None,
    ) -> dict[str, Any]:
        result = self._extractor.extract(
            text,
            expected=FactName(expected_question) if expected_question else None,
            known=KnownFacts(state=known_state),
        )
        return _found(result.facts)


class HybridSystem:
    def __init__(self, hybrid: Any) -> None:
        self._hybrid = hybrid
        self.name = f"Rules + {hybrid.model}"

    def extract(
        self,
        text: str,
        expected_question: str | None = None,
        known_state: str | None = None,
        language: str | None = None,
    ) -> dict[str, Any]:
        understood = self._hybrid.extract(
            text,
            expected=FactName(expected_question) if expected_question else None,
            known=KnownFacts(state=known_state),
            language=language,
        )
        return _found(understood.result.facts)


def _found(facts: Any) -> dict[str, Any]:
    found: dict[str, Any] = {}
    for item in facts:
        if item.declared_unknown:
            found[item.fact.value] = UNKNOWN
        elif item.value is not None and item.confidence >= 0.6:
            found[item.fact.value] = item.value
    return found


def load_cases(path: Path) -> list[dict[str, Any]]:
    return yaml.safe_load(path.read_text(encoding="utf-8"))["cases"]


def evaluate(
    extractor: Any, cases: list[dict[str, Any]]
) -> tuple[Scoreboard, dict[str, Scoreboard], list[tuple[str, str, list[str]]], float]:
    board = Scoreboard()
    by_condition: dict[str, Scoreboard] = {}
    failures = []
    started = time.perf_counter()
    for case in cases:
        predicted = {
            k: v
            for k, v in extractor.extract(
                str(case["text"]), case.get("expected_question"), case.get("known_state"), case.get("language")
            ).items()
            if k in SCORED
        }
        expected = case.get("expect") or {}
        problems = board.add(expected, predicted)
        by_condition.setdefault(case["condition"], Scoreboard()).add(expected, predicted)
        if problems:
            failures.append((case["id"], case["text"], problems))
    elapsed_ms = (time.perf_counter() - started) * 1000 / max(len(cases), 1)
    return board, by_condition, failures, elapsed_ms


def percent(value: float) -> str:
    return f"{value * 100:.1f}%"


def render(cases: list[dict[str, Any]], results: list[tuple[str, Any]], source: str, title: str) -> str:
    lines = [
        f"# Fact extraction evaluation: {title}",
        "",
        f"Generated {date.today().isoformat()} from `evaluation/{source}` ({len(cases)} utterances, DEMO DATA).",
        "Text-only: these utterances stand in for speech-recogniser output. Audio accuracy is measured separately",
        "by `run_asr_eval.py`.",
        "",
        "## Summary",
        "",
        "| System | Precision | Recall | F1 | Utterances fully correct | Time per utterance |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for name, (board, _, _, elapsed) in results:
        micro = board.micro
        lines.append(
            f"| {name} | {percent(micro.precision)} | {percent(micro.recall)} | {percent(micro.f1)} | "
            f"{board.exact_cases}/{board.total_cases} | {elapsed:.2f} ms |"
        )
    system_board, system_conditions, system_failures, _ = results[0][1]
    baseline_board, baseline_conditions, _, _ = results[-1][1]
    lines += [
        "",
        "## By condition",
        "",
        "| Condition | Utterances | System F1 | Baseline F1 |",
        "| --- | --- | --- | --- |",
    ]
    for condition in sorted(system_conditions):
        lines.append(
            f"| {condition} | {system_conditions[condition].total_cases} | "
            f"{percent(system_conditions[condition].micro.f1)} | {percent(baseline_conditions[condition].micro.f1)} |"
        )
    lines += [
        "",
        "## By fact",
        "",
        "| Fact | System precision | System recall | Baseline F1 |",
        "| --- | --- | --- | --- |",
    ]
    for fact in sorted(system_board.per_fact):
        score = system_board.per_fact[fact]
        base = baseline_board.per_fact.get(fact)
        lines.append(
            f"| {fact} | {percent(score.precision)} | {percent(score.recall)} | {percent(base.f1) if base else 'n/a'} |"
        )
    lines += ["", f"## Failed cases ({results[0][0]})", ""]
    if not system_failures:
        lines.append("None.")
    for case_id, text, problems in system_failures:
        lines.append(f"- **{case_id}** `{text}`: " + "; ".join(problems))
    lines += [
        "",
        "## How to read this",
        "",
        "- The baseline matches keywords only: no negation, no roles for places, no context from the current question.",
        "- A wrong value counts as both a false positive and a false negative.",
        "- Values extracted below the 0.6 confidence threshold are not counted, because the assistant asks the user",
        "  to confirm them instead of using them.",
    ]
    return "\n".join(lines) + "\n"


def _hybrid_system() -> HybridSystem:
    from app.core.config import get_settings
    from app.main import build_understanding

    settings = get_settings()
    if settings.gemini_api_key is None:
        raise SystemExit("Set KS_GEMINI_API_KEY in backend/.env to use --llm")
    return HybridSystem(build_understanding(settings.model_copy(update={"llm_mode": "auto"}), get_rulebook()))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Evaluate fact extraction against the keyword baseline.")
    parser.add_argument("--set", choices=["development", "heldout", "multilingual", "all"], default="all")
    parser.add_argument("--llm", action="store_true", help="Also evaluate rules plus the configured Gemini model")
    args = parser.parse_args(argv)
    chosen = SETS if args.set == "all" else {args.set: SETS[args.set]}
    system, baseline = SystemExtractor(), KeywordBaseline()
    hybrid = _hybrid_system() if args.llm else None
    for title, (source, report_name) in chosen.items():
        cases = load_cases(HERE / source)
        results = [(system.name, evaluate(system, cases)), (baseline.name, evaluate(baseline, cases))]
        if hybrid is not None:
            results.insert(0, (hybrid.name, evaluate(hybrid, cases)))
            report_name = report_name.replace(".md", "_llm.md")
        report = render(cases, results, source, title)
        path = HERE / "reports" / report_name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(report, encoding="utf-8")
        sys.stdout.write(report + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
