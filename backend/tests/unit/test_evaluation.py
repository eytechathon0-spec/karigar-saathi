from __future__ import annotations

import asyncio

import pytest

from evaluation.metrics import Scoreboard, char_error_rate, word_error_rate
from evaluation.run_asr_eval import Configuration, evaluate_configuration, render
from evaluation.run_extraction_eval import HERE, KeywordBaseline, SystemExtractor, evaluate, load_cases
from tests.speech_fakes import FakeTranscriber


def test_word_and_character_error_rate() -> None:
    assert word_error_rate("Turnover 15 lakh hai.", "turnover 15 lakh hai") == 0.0
    assert word_error_rate("main peetal banata hoon", "main pital banata hoon") == 0.25
    assert word_error_rate("", "") == 0.0
    assert word_error_rate("", "kuch") == 1.0
    assert char_error_rate("peetal", "pital") == pytest.approx(2 / 6)
    assert word_error_rate("सालाना बिक्री।", "सालाना बिक्री") == 0.0


def test_scoreboard_counts_wrong_values_twice() -> None:
    board = Scoreboard()
    problems = board.add({"annual_turnover": 1500000}, {"annual_turnover": 3200000, "state": "Delhi"})
    assert len(problems) == 2
    micro = board.micro
    assert (micro.true_positive, micro.false_positive, micro.false_negative) == (0, 2, 1)


@pytest.mark.parametrize("name", ["extraction_cases.yaml", "heldout_cases.yaml"])
def test_extractor_beats_keyword_baseline(name: str) -> None:
    cases = load_cases(HERE / name)
    system, _, _, _ = evaluate(SystemExtractor(), cases)
    baseline, _, _, _ = evaluate(KeywordBaseline(), cases)
    assert system.micro.f1 >= 0.9
    assert system.micro.f1 > baseline.micro.f1 + 0.2


def test_asr_evaluation_with_fake_transcriber(tmp_path) -> None:
    (tmp_path / "a.webm").write_bytes(b"\x00" * 2000)
    clips = [
        {
            "id": "A01",
            "file": "a.webm",
            "language": "hi-Latn",
            "condition": "quiet",
            "reference": "Main Moradabad mein peetal ka artware haath se banata hoon. Jaipur bhi bhejta hoon.",
            "known_state": "Uttar Pradesh",
            "expect": {
                "state": "Uttar Pradesh",
                "manufacturing_method": "handmade",
                "inter_state_sales": True,
                "supply_category": "goods",
            },
        },
        {"id": "A02", "file": "missing.webm", "reference": "kuch", "expect": {}},
    ]
    fake = FakeTranscriber()
    configuration = Configuration("fake + domain prompt", "whisper-large-v3", True)
    report = asyncio.run(evaluate_configuration(clips, tmp_path, fake, configuration, None))
    first, second = report.clips
    assert first.wer == 0.0
    assert first.fact_problems == []
    assert first.cost_usd == pytest.approx(10 / 3600 * 0.111, abs=1e-6)
    assert second.error is not None
    assert fake.calls[0]["language"] is None
    text = render([report], tmp_path / "manifest.yaml", None)
    assert "| fake + domain prompt | 2 | 1 |" in text
