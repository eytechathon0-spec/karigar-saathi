from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from app.domain.catalog import FACT_CATALOG, FactName

DERIVED_OPERANDS = frozenset(
    {
        "state_recognized",
        "on_handicraft_list",
        "handmade_classification",
        "composition_excluded_goods",
        "b2b_tax_upper_bound",
    }
)
COMPARISON_OPERATORS = frozenset({"eq", "ne", "in", "not_in", "gt", "gte", "lt", "lte", "known"})
REF_KINDS = frozenset({"threshold", "param"})


class ConditionError(ValueError):
    pass


@dataclass(frozen=True)
class Operand:
    kind: str
    name: str

    @property
    def key(self) -> str:
        return f"{self.kind}:{self.name}"


@dataclass(frozen=True)
class ValueRef:
    kind: str
    value: Any


@dataclass(frozen=True)
class Compare:
    operand: Operand
    operator: str
    ref: ValueRef


@dataclass(frozen=True)
class AllOf:
    children: tuple[Node, ...]


@dataclass(frozen=True)
class AnyOf:
    children: tuple[Node, ...]


@dataclass(frozen=True)
class NotOf:
    child: Node


Node = Compare | AllOf | AnyOf | NotOf


@dataclass(frozen=True)
class TriResult:
    value: bool | None
    unknown: frozenset[str] = frozenset()


TRUE = TriResult(True)
FALSE = TriResult(False)


def parse_condition(raw: Any) -> Node:
    if not isinstance(raw, dict):
        raise ConditionError(f"Condition must be a mapping, got {type(raw).__name__}")
    if not raw:
        return AllOf(())
    for combinator in ("all", "any"):
        if combinator in raw:
            if len(raw) != 1:
                raise ConditionError(f"'{combinator}' must be the only key in its mapping")
            items = raw[combinator]
            if not isinstance(items, list):
                raise ConditionError(f"'{combinator}' expects a list")
            children = tuple(parse_condition(item) for item in items)
            return AllOf(children) if combinator == "all" else AnyOf(children)
    if "not" in raw:
        if len(raw) != 1:
            raise ConditionError("'not' must be the only key in its mapping")
        return NotOf(parse_condition(raw["not"]))
    return _parse_compare(raw)


def _parse_compare(raw: dict[str, Any]) -> Compare:
    operand_keys = [k for k in ("fact", "derived") if k in raw]
    if len(operand_keys) != 1:
        raise ConditionError(f"Comparison needs exactly one of 'fact' or 'derived': {raw}")
    kind = operand_keys[0]
    name = raw[kind]
    if kind == "fact":
        try:
            FactName(name)
        except ValueError as exc:
            raise ConditionError(f"Unknown fact '{name}'") from exc
    elif name not in DERIVED_OPERANDS:
        raise ConditionError(f"Unknown derived operand '{name}'")
    operators = [k for k in raw if k != kind]
    if len(operators) != 1 or operators[0] not in COMPARISON_OPERATORS:
        raise ConditionError(f"Comparison needs exactly one operator from {sorted(COMPARISON_OPERATORS)}: {raw}")
    operator = operators[0]
    return Compare(Operand(kind, name), operator, _parse_ref(operator, raw[operator]))


def _parse_ref(operator: str, raw: Any) -> ValueRef:
    if operator == "known":
        if not isinstance(raw, bool):
            raise ConditionError("'known' expects true or false")
        return ValueRef("literal", raw)
    if isinstance(raw, dict):
        if len(raw) != 1:
            raise ConditionError(f"Value reference must have one key: {raw}")
        kind, value = next(iter(raw.items()))
        if kind not in REF_KINDS:
            raise ConditionError(f"Unknown value reference '{kind}'")
        return ValueRef(kind, value)
    if operator in ("in", "not_in") and not isinstance(raw, list):
        raise ConditionError(f"'{operator}' expects a list")
    return ValueRef("literal", tuple(raw) if isinstance(raw, list) else raw)


def iter_compares(node: Node):
    if isinstance(node, Compare):
        yield node
    elif isinstance(node, NotOf):
        yield from iter_compares(node.child)
    else:
        for child in node.children:
            yield from iter_compares(child)


def operand_keys(node: Node) -> set[str]:
    return {compare.operand.key for compare in iter_compares(node)}


OperandResolver = Callable[[Operand], Any]
RefResolver = Callable[[ValueRef], tuple[Any, str | None]]


def evaluate(node: Node, resolve_operand: OperandResolver, resolve_ref: RefResolver) -> TriResult:
    if isinstance(node, Compare):
        return _evaluate_compare(node, resolve_operand, resolve_ref)
    if isinstance(node, NotOf):
        inner = evaluate(node.child, resolve_operand, resolve_ref)
        if inner.value is None:
            return inner
        return TRUE if inner.value is False else FALSE
    results = [evaluate(child, resolve_operand, resolve_ref) for child in node.children]
    if isinstance(node, AllOf):
        if any(r.value is False for r in results):
            return FALSE
        unknown = [r for r in results if r.value is None]
        if unknown:
            return TriResult(None, frozenset().union(*(r.unknown for r in unknown)))
        return TRUE
    if any(r.value is True for r in results):
        return TRUE
    unknown = [r for r in results if r.value is None]
    if unknown:
        return TriResult(None, frozenset().union(*(r.unknown for r in unknown)))
    return FALSE


def _evaluate_compare(node: Compare, resolve_operand: OperandResolver, resolve_ref: RefResolver) -> TriResult:
    left = resolve_operand(node.operand)
    if node.operator == "known":
        return TriResult((left is not None) is node.ref.value)
    right, unknown_key = resolve_ref(node.ref)
    unknown: set[str] = set()
    if left is None:
        unknown.add(node.operand.key)
    if right is None:
        unknown.add(unknown_key or f"{node.ref.kind}:{node.ref.value}")
    if unknown:
        return TriResult(None, frozenset(unknown))
    return TRUE if _compare(node.operator, left, right) else FALSE


def _compare(operator: str, left: Any, right: Any) -> bool:
    if operator == "eq":
        return left == right
    if operator == "ne":
        return left != right
    if operator == "in":
        return left in right
    if operator == "not_in":
        return left not in right
    if isinstance(left, bool) or isinstance(right, bool):
        raise ConditionError(f"Operator '{operator}' cannot compare boolean values")
    if operator == "gt":
        return left > right
    if operator == "gte":
        return left >= right
    if operator == "lt":
        return left < right
    return left <= right


def fact_operand_specs() -> dict[str, FactName]:
    return {f"fact:{name.value}": name for name in FACT_CATALOG}
