from __future__ import annotations

import hashlib
import os
from dataclasses import dataclass
from datetime import date
from functools import lru_cache
from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from app.domain.decision import Citation, Pathway, Verdict
from app.engine.conditions import ConditionError, Node, ValueRef, iter_compares, parse_condition

REQUIRED_FILES = (
    "registration_thresholds.yaml",
    "handicraft_exemptions.yaml",
    "handicraft_list.yaml",
    "ecommerce_rules.yaml",
    "composition_scheme.yaml",
    "rule_14a.yaml",
    "authentication_rules.yaml",
    "unresolved_cases.yaml",
)

ALLOWED_FILE_KEYS = frozenset(
    {
        "version",
        "last_reviewed",
        "description",
        "sources",
        "states",
        "thresholds",
        "parameters",
        "rules",
        "items",
        "list_complete",
        "definition",
        "rate_citation",
        "composition_excluded_goods",
        "requirements",
        "options",
        "cases",
    }
)

DEFAULT_RULES_DIR = Path(__file__).resolve().parents[2] / "rules"


class RulebookError(ValueError):
    pass


class RuleOutcome(BaseModel):
    model_config = ConfigDict(extra="forbid")

    pathway: Pathway | None = None
    verdict: Verdict
    explanation: str
    unresolved_case: str | None = None
    conditions_to_meet: list[str] = Field(default_factory=list)


class Rule(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str = Field(pattern=r"^[A-Z0-9]+(-[A-Z0-9]+)*$")
    name: str
    kind: Literal["pathway", "option", "requirement"]
    target: str
    priority: int
    conditions: dict[str, Any]
    threshold: str | None = None
    exclusions: list[dict[str, Any]] = Field(default_factory=list)
    outcome: RuleOutcome
    citation: Citation
    effective_from: date
    effective_to: date | None = None
    status: Literal["established", "secondary_source", "unresolved"]
    ca_verification_required: bool
    source_file: str = ""

    @model_validator(mode="after")
    def _check_outcome(self) -> Rule:
        if self.kind == "pathway" and self.outcome.pathway is None:
            raise ValueError(f"{self.id}: pathway rules must set outcome.pathway")
        if self.kind != "pathway" and self.outcome.pathway is not None:
            raise ValueError(f"{self.id}: only pathway rules may set outcome.pathway")
        if self.outcome.pathway is Pathway.HUMAN_REVIEW and not self.outcome.unresolved_case:
            raise ValueError(f"{self.id}: HUMAN_REVIEW outcomes must name an unresolved case")
        if self.effective_to is not None and self.effective_to < self.effective_from:
            raise ValueError(f"{self.id}: effective_to precedes effective_from")
        return self

    def in_force(self, as_of: date) -> bool:
        if as_of < self.effective_from:
            return False
        return self.effective_to is None or as_of <= self.effective_to


class Threshold(BaseModel):
    model_config = ConfigDict(extra="forbid")

    description: str
    default: int = Field(ge=0)
    overrides: dict[str, int] = Field(default_factory=dict)
    citation: Citation

    def for_state(self, state: str) -> int:
        return self.overrides.get(state, self.default)


class RequirementDefinition(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    title: str
    applies_to: list[Pathway]
    fallback_explanation: str


class OptionDefinition(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    title: str
    applies_to: list[Pathway]


class UnresolvedCase(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    title: str
    description: str
    questions_for_ca: list[str]


class HandicraftItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    hsn: str = Field(pattern=r"^\d{2,8}$")
    description: str
    total_rate_percent: float
    keywords: list[str]


class KeywordList(BaseModel):
    model_config = ConfigDict(extra="forbid")

    keywords: list[str]
    citation: Citation


class HandicraftDefinition(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: str
    citation: Citation


class StateTable(BaseModel):
    model_config = ConfigDict(extra="forbid")

    canonical: list[str]
    aliases: dict[str, str] = Field(default_factory=dict)


@dataclass
class Rulebook:
    version: str
    declared_versions: dict[str, str]
    rules: list[Rule]
    compiled: dict[str, Node]
    compiled_exclusions: dict[str, tuple[Node, ...]]
    thresholds: dict[str, Threshold]
    parameters: dict[str, float]
    states: StateTable
    handicraft_items: list[HandicraftItem]
    handicraft_list_complete: bool
    handicraft_definition: HandicraftDefinition
    handicraft_rate_citation: Citation
    composition_excluded_goods: KeywordList
    requirements: list[RequirementDefinition]
    options: list[OptionDefinition]
    cases: dict[str, UnresolvedCase]

    def rules_for(self, kind: str, as_of: date, target: str | None = None) -> list[Rule]:
        selected = [
            rule
            for rule in self.rules
            if rule.kind == kind and rule.in_force(as_of) and (target is None or rule.target == target)
        ]
        return sorted(selected, key=lambda rule: (rule.priority, rule.id))

    def all_rules_for_target(self, target: str) -> list[Rule]:
        return sorted(
            (rule for rule in self.rules if rule.target == target),
            key=lambda rule: (rule.priority, rule.id),
        )

    def rule(self, rule_id: str) -> Rule:
        for rule in self.rules:
            if rule.id == rule_id:
                return rule
        raise KeyError(rule_id)

    def match_handicraft(self, product: str) -> HandicraftItem | None:
        lowered = product.casefold()
        best: tuple[int, HandicraftItem] | None = None
        for item in self.handicraft_items:
            for keyword in item.keywords:
                if keyword.casefold() in lowered and (best is None or len(keyword) > best[0]):
                    best = (len(keyword), item)
        return best[1] if best else None

    def canonical_state(self, raw: str) -> str | None:
        lowered = " ".join(raw.split()).casefold()
        for state in self.states.canonical:
            if state.casefold() == lowered:
                return state
        return self.states.aliases.get(lowered)


def _read_yaml(path: Path) -> dict[str, Any]:
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        raise RulebookError(f"{path.name}: invalid YAML: {exc}") from exc
    if not isinstance(data, dict):
        raise RulebookError(f"{path.name}: top level must be a mapping")
    unknown = set(data) - ALLOWED_FILE_KEYS
    if unknown:
        raise RulebookError(f"{path.name}: unknown top-level keys {sorted(unknown)}")
    if "version" not in data:
        raise RulebookError(f"{path.name}: missing version")
    return data


def _single(files: dict[str, dict[str, Any]], key: str) -> tuple[str, Any]:
    owners = [(name, data[key]) for name, data in files.items() if key in data]
    if len(owners) != 1:
        raise RulebookError(f"Exactly one rule file must define '{key}', found {len(owners)}")
    return owners[0]


def load_rulebook(directory: Path | str = DEFAULT_RULES_DIR) -> Rulebook:
    root = Path(directory)
    if not root.is_dir():
        raise RulebookError(f"Rules directory not found: {root}")
    missing = [name for name in REQUIRED_FILES if not (root / name).is_file()]
    if missing:
        raise RulebookError(f"Missing rule files: {missing}")
    paths = sorted(root.glob("*.yaml"))
    files = {path.name: _read_yaml(path) for path in paths}
    digest = hashlib.sha256()
    for path in paths:
        digest.update(path.name.encode())
        digest.update(path.read_bytes())

    try:
        rules = [
            Rule.model_validate({**raw, "source_file": name})
            for name, data in files.items()
            for raw in data.get("rules") or []
        ]
        _, raw_thresholds = _single(files, "thresholds")
        thresholds = {k: Threshold.model_validate(v) for k, v in raw_thresholds.items()}
        _, raw_parameters = _single(files, "parameters")
        _, raw_states = _single(files, "states")
        _, raw_items = _single(files, "items")
        _, list_complete = _single(files, "list_complete")
        _, raw_definition = _single(files, "definition")
        _, raw_rate = _single(files, "rate_citation")
        _, raw_excluded = _single(files, "composition_excluded_goods")
        requirements = [
            RequirementDefinition.model_validate(raw)
            for data in files.values()
            for raw in data.get("requirements") or []
        ]
        options = [OptionDefinition.model_validate(raw) for data in files.values() for raw in data.get("options") or []]
        _, raw_cases = _single(files, "cases")
        cases = {raw["id"]: UnresolvedCase.model_validate(raw) for raw in raw_cases}
        states = StateTable.model_validate(raw_states)
        states.aliases = {k.casefold(): v for k, v in states.aliases.items()}
        rulebook_data = {
            "thresholds": thresholds,
            "parameters": {k: float(v) for k, v in raw_parameters.items()},
            "states": states,
            "handicraft_items": [HandicraftItem.model_validate(item) for item in raw_items],
            "handicraft_list_complete": bool(list_complete),
            "handicraft_definition": HandicraftDefinition.model_validate(raw_definition),
            "handicraft_rate_citation": Citation.model_validate(raw_rate),
            "composition_excluded_goods": KeywordList.model_validate(raw_excluded),
            "requirements": requirements,
            "options": options,
            "cases": cases,
        }
    except ValidationError as exc:
        raise RulebookError(str(exc)) from exc

    compiled: dict[str, Node] = {}
    compiled_exclusions: dict[str, tuple[Node, ...]] = {}
    for rule in rules:
        if rule.id in compiled:
            raise RulebookError(f"Duplicate rule id {rule.id}")
        try:
            compiled[rule.id] = parse_condition(rule.conditions)
            compiled_exclusions[rule.id] = tuple(parse_condition(e) for e in rule.exclusions)
        except ConditionError as exc:
            raise RulebookError(f"{rule.id}: {exc}") from exc

    rulebook = Rulebook(
        version=digest.hexdigest()[:12],
        declared_versions={name: str(data["version"]) for name, data in files.items()},
        rules=rules,
        compiled=compiled,
        compiled_exclusions=compiled_exclusions,
        **rulebook_data,
    )
    _validate_references(rulebook)
    return rulebook


def _refs(node: Node) -> list[ValueRef]:
    return [compare.ref for compare in iter_compares(node)]


def _validate_references(rulebook: Rulebook) -> None:
    canonical = set(rulebook.states.canonical)
    for name, threshold in rulebook.thresholds.items():
        unknown_states = set(threshold.overrides) - canonical
        if unknown_states:
            raise RulebookError(f"Threshold {name} overrides unknown states {sorted(unknown_states)}")
    unknown_alias_targets = set(rulebook.states.aliases.values()) - canonical
    if unknown_alias_targets:
        raise RulebookError(f"State aliases point to unknown states {sorted(unknown_alias_targets)}")
    requirement_ids = {r.id for r in rulebook.requirements}
    option_ids = {o.id for o in rulebook.options}
    for rule in rulebook.rules:
        if rule.kind == "pathway" and rule.target != "GST_REGISTRATION":
            raise RulebookError(f"{rule.id}: pathway rules must target GST_REGISTRATION")
        if rule.kind == "requirement" and rule.target not in requirement_ids:
            raise RulebookError(f"{rule.id}: unknown requirement target {rule.target}")
        if rule.kind == "option" and rule.target not in option_ids:
            raise RulebookError(f"{rule.id}: unknown option target {rule.target}")
        if rule.threshold is not None and rule.threshold not in rulebook.thresholds:
            raise RulebookError(f"{rule.id}: unknown threshold {rule.threshold}")
        case = rule.outcome.unresolved_case
        if case is not None and case not in rulebook.cases:
            raise RulebookError(f"{rule.id}: unknown unresolved case {case}")
        nodes = [rulebook.compiled[rule.id], *rulebook.compiled_exclusions[rule.id]]
        for node in nodes:
            for ref in _refs(node):
                if ref.kind == "threshold" and ref.value not in rulebook.thresholds:
                    raise RulebookError(f"{rule.id}: unknown threshold reference {ref.value}")
                if ref.kind == "param" and ref.value not in rulebook.parameters:
                    raise RulebookError(f"{rule.id}: unknown parameter reference {ref.value}")
    for definition in rulebook.requirements:
        if not rulebook.all_rules_for_target(definition.id):
            raise RulebookError(f"Requirement {definition.id} has no rules")
    for definition in rulebook.options:
        if not rulebook.all_rules_for_target(definition.id):
            raise RulebookError(f"Option {definition.id} has no rules")


def rules_directory() -> Path:
    configured = os.environ.get("KS_RULES_DIR")
    return Path(configured) if configured else DEFAULT_RULES_DIR


@lru_cache(maxsize=4)
def _cached_rulebook(directory: str) -> Rulebook:
    return load_rulebook(directory)


def get_rulebook() -> Rulebook:
    return _cached_rulebook(str(rules_directory()))
