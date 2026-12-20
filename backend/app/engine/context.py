from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from typing import Any

from app.domain.catalog import FACT_CATALOG, FactKind, FactName, fact_spec, is_valid_hsn
from app.domain.facts import FactRecord, FactSheet, FactStatus
from app.engine.conditions import Operand, ValueRef
from app.engine.formatting import format_inr
from app.engine.rulebook import Rulebook

HANDMADE = "handmade"
MACHINE = "machine"
MIXED_SELLER = "mixed_seller"
HANDMADE_DOMAIN = (HANDMADE, MACHINE, MIXED_SELLER)

DERIVED_FACTS: dict[str, tuple[FactName, ...]] = {
    "derived:state_recognized": (FactName.STATE,),
    "derived:on_handicraft_list": (FactName.HSN_CODE, FactName.PRODUCT_CATEGORY),
    "derived:handmade_classification": (
        FactName.MANUFACTURING_METHOD,
        FactName.HANDMADE_PERCENTAGE,
    ),
    "derived:composition_excluded_goods": (FactName.PRODUCT_CATEGORY,),
    "derived:b2b_tax_upper_bound": (FactName.ANNUAL_TURNOVER,),
}


@dataclass(frozen=True)
class Dimension:
    operand: str
    values: tuple[Any, ...]
    origin: FactStatus
    facts: tuple[FactName, ...]
    question: FactName | None
    classification: bool = False


@dataclass
class EvaluationContext:
    sheet: FactSheet
    rulebook: Rulebook
    as_of: date
    state: str | None
    thresholds: dict[str, int | None]
    parameters: dict[str, float]
    fixed: dict[str, Any] = field(default_factory=dict)
    dimensions: dict[str, Dimension] = field(default_factory=dict)
    handicraft_match: str | None = None

    def facts_for_operand(self, key: str) -> tuple[FactName, ...]:
        if key in DERIVED_FACTS:
            return DERIVED_FACTS[key]
        if key.startswith("fact:"):
            return (FactName(key.removeprefix("fact:")),)
        if key.startswith("threshold:"):
            return (FactName.STATE,)
        return ()

    def values_for(self, assignment: dict[str, Any]) -> dict[str, Any]:
        values = {**self.fixed, **assignment}
        turnover = values.get("fact:annual_turnover")
        rate = self.parameters.get("max_gst_rate_for_bounds")
        values["derived:b2b_tax_upper_bound"] = None if turnover is None or rate is None else turnover * rate / 12
        return values

    def resolver(self, assignment: dict[str, Any]):
        values = self.values_for(assignment)

        def resolve_operand(operand: Operand) -> Any:
            return values.get(operand.key)

        def resolve_ref(ref: ValueRef) -> tuple[Any, str | None]:
            if ref.kind == "literal":
                return ref.value, None
            if ref.kind == "threshold":
                return self.thresholds.get(ref.value), "fact:state"
            return self.parameters.get(ref.value), f"param:{ref.value}"

        return resolve_operand, resolve_ref

    def template_values(self) -> dict[str, Any]:
        values: dict[str, Any] = {
            "state": self.state or "the State",
            "annual_turnover": format_inr(self.sheet.value(FactName.ANNUAL_TURNOVER)),
            "b2b_monthly_output_tax": format_inr(self.sheet.value(FactName.B2B_MONTHLY_OUTPUT_TAX)),
        }
        for key, amount in self.thresholds.items():
            values[f"threshold_{key}"] = format_inr(amount)
        for key, amount in self.parameters.items():
            values[key] = format_inr(amount) if amount >= 1 else amount
        return values


def _fact_operand(record: FactRecord) -> tuple[Any, Dimension | None]:
    spec = fact_spec(record.name)
    key = f"fact:{record.name.value}"
    if record.status is FactStatus.CONFIRMED:
        return record.value, None
    if record.status is FactStatus.CONFLICTING:
        return None, Dimension(key, tuple(record.candidates), FactStatus.CONFLICTING, (record.name,), None)
    question = None if record.declared_unknown else record.name
    if record.status is FactStatus.UNCERTAIN:
        if spec.enumerable:
            values = tuple(record.candidates) if record.candidates else spec.domain
            return None, Dimension(key, values, FactStatus.UNCERTAIN, (record.name,), question)
        if spec.kind is FactKind.COUNT:
            return None, Dimension(key, (0, 1), FactStatus.UNCERTAIN, (record.name,), question)
        return None, None
    if spec.enumerable:
        return None, Dimension(key, spec.domain, FactStatus.PENDING, (record.name,), record.name)
    if spec.kind is FactKind.COUNT:
        return None, Dimension(key, (0, 1), FactStatus.PENDING, (record.name,), record.name)
    return None, None


def _handmade_from_percentage(percentage: int) -> str:
    if percentage >= 100:
        return HANDMADE
    if percentage <= 0:
        return MACHINE
    return MIXED_SELLER


def _handmade_dimension(sheet: FactSheet) -> tuple[Any, Dimension | None]:
    key = "derived:handmade_classification"
    facts = DERIVED_FACTS[key]
    percentage = sheet.record(FactName.HANDMADE_PERCENTAGE)
    method = sheet.record(FactName.MANUFACTURING_METHOD)
    if percentage.status is FactStatus.CONFIRMED:
        return _handmade_from_percentage(percentage.value), None
    if percentage.status is FactStatus.CONFLICTING:
        values = tuple(dict.fromkeys(_handmade_from_percentage(v) for v in percentage.candidates))
        return None, Dimension(key, values, FactStatus.CONFLICTING, facts, None)
    if method.status is FactStatus.CONFLICTING:
        values = tuple(dict.fromkeys(v if v != "mixed" else MIXED_SELLER for v in method.candidates))
        return None, Dimension(key, values, FactStatus.CONFLICTING, facts, None)
    if method.status is FactStatus.CONFIRMED and method.value in (HANDMADE, MACHINE):
        return method.value, None
    if method.status is FactStatus.CONFIRMED or method.status is FactStatus.UNCERTAIN:
        question = None if percentage.declared_unknown else FactName.HANDMADE_PERCENTAGE
        return None, Dimension(key, HANDMADE_DOMAIN, FactStatus.UNCERTAIN, facts, question)
    if percentage.status is FactStatus.UNCERTAIN:
        question = None if percentage.declared_unknown else FactName.HANDMADE_PERCENTAGE
        return None, Dimension(key, HANDMADE_DOMAIN, FactStatus.UNCERTAIN, facts, question)
    return None, Dimension(key, HANDMADE_DOMAIN, FactStatus.PENDING, facts, FactName.MANUFACTURING_METHOD)


def _product_matches(rulebook: Rulebook, product: str) -> str | None:
    lowered = product.casefold()
    for item in rulebook.handicraft_items:
        if any(keyword.casefold() in lowered for keyword in item.keywords):
            return item.hsn
    return None


def _handicraft_dimension(sheet: FactSheet, rulebook: Rulebook) -> tuple[Any, Dimension | None, str | None]:
    key = "derived:on_handicraft_list"
    facts = DERIVED_FACTS[key]
    both = (True, False)
    hsn = sheet.record(FactName.HSN_CODE)
    product = sheet.record(FactName.PRODUCT_CATEGORY)
    if hsn.status is FactStatus.CONFIRMED:
        code = hsn.value
        if not is_valid_hsn(code):
            return None, Dimension(key, both, FactStatus.UNCERTAIN, facts, None, classification=True), None
        for item in rulebook.handicraft_items:
            if code.startswith(item.hsn):
                return True, None, item.hsn
        partial = [item.hsn for item in rulebook.handicraft_items if item.hsn.startswith(code)]
        if partial:
            return None, Dimension(key, both, FactStatus.UNCERTAIN, facts, None, classification=True), partial[0]
        if rulebook.handicraft_list_complete:
            return False, None, None
        return None, Dimension(key, both, FactStatus.UNCERTAIN, facts, None, classification=True), None
    if hsn.status is FactStatus.CONFLICTING:
        return None, Dimension(key, both, FactStatus.CONFLICTING, facts, None, classification=True), None
    if hsn.status is FactStatus.UNCERTAIN:
        question = None if hsn.declared_unknown else FactName.HSN_CODE
        return None, Dimension(key, both, FactStatus.UNCERTAIN, facts, question, classification=True), None
    if product.status is FactStatus.CONFIRMED:
        probable = _product_matches(rulebook, product.value)
        return None, Dimension(key, both, FactStatus.UNCERTAIN, facts, FactName.HSN_CODE, classification=True), probable
    if product.status in (FactStatus.UNCERTAIN, FactStatus.CONFLICTING):
        return None, Dimension(key, both, FactStatus.UNCERTAIN, facts, FactName.HSN_CODE, classification=True), None
    return None, Dimension(key, both, FactStatus.PENDING, facts, FactName.PRODUCT_CATEGORY, classification=True), None


def _excluded_goods_dimension(sheet: FactSheet, rulebook: Rulebook) -> tuple[Any, Dimension | None]:
    key = "derived:composition_excluded_goods"
    product = sheet.record(FactName.PRODUCT_CATEGORY)
    if product.status is FactStatus.CONFIRMED:
        lowered = product.value.casefold()
        keywords = rulebook.composition_excluded_goods.keywords
        return any(k.casefold() in lowered for k in keywords), None
    origin = FactStatus.PENDING if product.status is FactStatus.PENDING else product.status
    return None, Dimension(key, (True, False), origin, (FactName.PRODUCT_CATEGORY,), FactName.PRODUCT_CATEGORY)


def build_context(sheet: FactSheet, rulebook: Rulebook, as_of: date) -> EvaluationContext:
    state_record = sheet.record(FactName.STATE)
    state = None
    state_recognized: bool | None = None
    if state_record.status is FactStatus.CONFIRMED:
        state = rulebook.canonical_state(state_record.value)
        state_recognized = state is not None
    thresholds = {
        name: (threshold.for_state(state) if state else None) for name, threshold in rulebook.thresholds.items()
    }
    context = EvaluationContext(
        sheet=sheet,
        rulebook=rulebook,
        as_of=as_of,
        state=state,
        thresholds=thresholds,
        parameters=dict(rulebook.parameters),
    )
    context.fixed["derived:state_recognized"] = state_recognized
    for name in FACT_CATALOG:
        value, dimension = _fact_operand(sheet.record(name))
        key = f"fact:{name.value}"
        if dimension is None:
            context.fixed[key] = value
        else:
            context.dimensions[key] = dimension
    value, dimension = _handmade_dimension(sheet)
    if dimension is None:
        context.fixed["derived:handmade_classification"] = value
    else:
        context.dimensions["derived:handmade_classification"] = dimension
    value, dimension, match = _handicraft_dimension(sheet, rulebook)
    context.handicraft_match = match
    if dimension is None:
        context.fixed["derived:on_handicraft_list"] = value
    else:
        context.dimensions["derived:on_handicraft_list"] = dimension
    value, dimension = _excluded_goods_dimension(sheet, rulebook)
    if dimension is None:
        context.fixed["derived:composition_excluded_goods"] = value
    else:
        context.dimensions["derived:composition_excluded_goods"] = dimension
    return context
