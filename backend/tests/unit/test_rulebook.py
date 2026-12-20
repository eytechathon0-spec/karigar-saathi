from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from app.engine.rulebook import DEFAULT_RULES_DIR, REQUIRED_FILES, RulebookError, load_rulebook


def test_all_required_files_exist() -> None:
    for name in REQUIRED_FILES:
        assert (DEFAULT_RULES_DIR / name).is_file()


def test_rule_ids_are_unique_and_rules_are_versioned(rulebook) -> None:
    ids = [rule.id for rule in rulebook.rules]
    assert len(ids) == len(set(ids))
    assert all(rule.effective_from for rule in rulebook.rules)
    assert set(rulebook.declared_versions) == set(REQUIRED_FILES)
    assert len(rulebook.version) == 12


def test_every_rule_has_a_complete_citation(rulebook) -> None:
    for rule in rulebook.rules:
        citation = rule.citation
        assert citation.document_title
        assert citation.notification
        assert citation.clause
        assert citation.effective_date
        assert citation.source_url.startswith("https://")


def test_unresolved_rules_require_ca_verification(rulebook) -> None:
    for rule in rulebook.rules:
        if rule.status == "unresolved":
            assert rule.ca_verification_required
            assert rule.outcome.unresolved_case in rulebook.cases


def test_required_unresolved_questions_are_encoded(rulebook) -> None:
    titles = {case.title for case in rulebook.cases.values()}
    assert "Handicraft exemption for marketplace sales to other States" in titles
    assert "Mixed seller counted against the handicraft limit" in titles
    assert "Goods and services supplier making inter-State supplies" in titles


def test_job_work_registration_is_decided_not_escalated(rulebook) -> None:
    job_work_rules = [r for r in rulebook.rules if "job_work" in str(r.conditions)]
    assert {r.id for r in job_work_rules if r.kind == "pathway"} == {"REG-050", "REG-051"}
    assert all(
        r.outcome.pathway is not None and r.outcome.pathway.value != "HUMAN_REVIEW"
        for r in job_work_rules
        if r.kind == "pathway"
    )


def test_thresholds_cover_every_state(rulebook) -> None:
    for threshold in rulebook.thresholds.values():
        for state in rulebook.states.canonical:
            assert threshold.for_state(state) > 0


@pytest.mark.parametrize(
    ("raw", "expected"),
    [("UP", "Uttar Pradesh"), ("uttar pradesh", "Uttar Pradesh"), ("Orissa", "Odisha"), ("Atlantis", None)],
)
def test_state_normalisation(rulebook, raw: str, expected: str | None) -> None:
    assert rulebook.canonical_state(raw) == expected


def test_handicraft_list_is_marked_incomplete(rulebook) -> None:
    assert rulebook.handicraft_list_complete is False
    assert any(item.hsn == "741980" for item in rulebook.handicraft_items)


@pytest.fixture
def rules_copy(tmp_path: Path) -> Path:
    target = tmp_path / "rules"
    shutil.copytree(DEFAULT_RULES_DIR, target)
    return target


def test_missing_rule_file_is_rejected(rules_copy: Path) -> None:
    (rules_copy / "rule_14a.yaml").unlink()
    with pytest.raises(RulebookError, match="Missing rule files"):
        load_rulebook(rules_copy)


def test_invalid_yaml_is_rejected(rules_copy: Path) -> None:
    (rules_copy / "rule_14a.yaml").write_text("rules: [unclosed", encoding="utf-8")
    with pytest.raises(RulebookError, match="invalid YAML"):
        load_rulebook(rules_copy)


def test_unknown_threshold_reference_is_rejected(rules_copy: Path) -> None:
    path = rules_copy / "ecommerce_rules.yaml"
    path.write_text(
        path.read_text(encoding="utf-8").replace("{threshold: goods_exclusive}", "{threshold: imaginary}", 1),
        encoding="utf-8",
    )
    with pytest.raises(RulebookError, match="imaginary"):
        load_rulebook(rules_copy)


def test_unknown_fact_in_condition_is_rejected(rules_copy: Path) -> None:
    path = rules_copy / "ecommerce_rules.yaml"
    path.write_text(
        path.read_text(encoding="utf-8").replace("fact: ecommerce_sales", "fact: drone_sales", 1), encoding="utf-8"
    )
    with pytest.raises(RulebookError, match="drone_sales"):
        load_rulebook(rules_copy)


def test_rule_without_citation_url_is_rejected(rules_copy: Path) -> None:
    path = rules_copy / "unresolved_cases.yaml"
    text = path.read_text(encoding="utf-8").replace("    source_url:", "    removed_url:")
    path.write_text(text, encoding="utf-8")
    with pytest.raises(RulebookError):
        load_rulebook(rules_copy)


def test_duplicate_rule_ids_are_rejected(rules_copy: Path) -> None:
    path = rules_copy / "ecommerce_rules.yaml"
    path.write_text(path.read_text(encoding="utf-8").replace("id: ECO-011", "id: ECO-010"), encoding="utf-8")
    with pytest.raises(RulebookError, match="Duplicate"):
        load_rulebook(rules_copy)
