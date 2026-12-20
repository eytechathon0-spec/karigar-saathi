from __future__ import annotations

from typing import Any

import pytest

from app.engine.conditions import ConditionError, Operand, ValueRef, evaluate, operand_keys, parse_condition


def _run(raw: dict[str, Any], values: dict[str, Any], thresholds: dict[str, Any] | None = None):
    node = parse_condition(raw)

    def resolve_operand(operand: Operand) -> Any:
        return values.get(operand.key)

    def resolve_ref(ref: ValueRef):
        if ref.kind == "literal":
            return ref.value, None
        return (thresholds or {}).get(ref.value), "fact:state"

    return evaluate(node, resolve_operand, resolve_ref)


def test_empty_condition_is_true() -> None:
    assert _run({}, {}).value is True


def test_all_is_false_when_any_child_false_even_if_others_unknown() -> None:
    result = _run(
        {"all": [{"fact": "inter_state_sales", "eq": True}, {"fact": "annual_turnover", "gt": 10}]},
        {"fact:inter_state_sales": False},
    )
    assert result.value is False


def test_all_is_unknown_with_unknown_operands_reported() -> None:
    result = _run(
        {"all": [{"fact": "inter_state_sales", "eq": True}, {"fact": "annual_turnover", "gt": 10}]},
        {"fact:inter_state_sales": True},
    )
    assert result.value is None
    assert result.unknown == {"fact:annual_turnover"}


def test_any_is_true_when_one_child_true() -> None:
    raw = {"any": [{"fact": "inter_state_sales", "eq": True}, {"fact": "annual_turnover", "gt": 10}]}
    assert _run(raw, {"fact:inter_state_sales": True}).value is True


def test_not_inverts_and_preserves_unknown() -> None:
    assert _run({"not": {"fact": "pan_available", "eq": True}}, {"fact:pan_available": False}).value is True
    assert _run({"not": {"fact": "pan_available", "eq": True}}, {}).value is None


def test_threshold_reference_unknown_without_state() -> None:
    result = _run({"fact": "annual_turnover", "gt": {"threshold": "goods_exclusive"}}, {"fact:annual_turnover": 5}, {})
    assert result.value is None
    assert result.unknown == {"fact:state"}


def test_known_operator_is_never_unknown() -> None:
    assert _run({"fact": "b2b_monthly_output_tax", "known": False}, {}).value is True
    assert _run({"fact": "b2b_monthly_output_tax", "known": True}, {}).value is False


@pytest.mark.parametrize(
    ("operator", "left", "right", "expected"),
    [
        ("eq", 5, 5, True),
        ("ne", 5, 5, False),
        ("gt", 6, 5, True),
        ("gte", 5, 5, True),
        ("lt", 4, 5, True),
        ("lte", 6, 5, False),
        ("in", "goods", ["goods", "mixed"], True),
        ("not_in", "goods", ["services"], True),
    ],
)
def test_comparison_operators(operator: str, left: Any, right: Any, expected: bool) -> None:
    assert _run({"fact": "annual_turnover", operator: right}, {"fact:annual_turnover": left}).value is expected


@pytest.mark.parametrize(
    "raw",
    [
        {"fact": "no_such_fact", "eq": 1},
        {"derived": "no_such_value", "eq": 1},
        {"fact": "annual_turnover", "between": 1},
        {"fact": "annual_turnover", "gt": 1, "lt": 5},
        {"all": [], "any": []},
        {"fact": "annual_turnover", "gt": {"lookup": "x"}},
        {"fact": "supply_category", "in": "goods"},
        {"fact": "pan_available", "known": "yes"},
    ],
)
def test_invalid_conditions_are_rejected(raw: dict[str, Any]) -> None:
    with pytest.raises(ConditionError):
        parse_condition(raw)


def test_operand_keys_collects_nested_operands() -> None:
    node = parse_condition(
        {"all": [{"fact": "state", "known": True}, {"any": [{"derived": "on_handicraft_list", "eq": True}]}]}
    )
    assert operand_keys(node) == {"fact:state", "derived:on_handicraft_list"}
