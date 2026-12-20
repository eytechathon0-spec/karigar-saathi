from __future__ import annotations

import re
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any


class FactName(StrEnum):
    BUSINESS_NAME = "business_name"
    OWNER_NAME = "owner_name"
    STATE = "state"
    DISTRICT = "district"
    BUSINESS_TYPE = "business_type"
    ANNUAL_TURNOVER = "annual_turnover"
    SUPPLY_CATEGORY = "supply_category"
    PRODUCT_CATEGORY = "product_category"
    HSN_CODE = "hsn_code"
    MANUFACTURING_METHOD = "manufacturing_method"
    HANDMADE_PERCENTAGE = "handmade_percentage"
    INTRA_STATE_SALES = "intra_state_sales"
    INTER_STATE_SALES = "inter_state_sales"
    INTER_STATE_DESTINATIONS = "inter_state_destinations"
    ECOMMERCE_SALES = "ecommerce_sales"
    MARKETPLACE_NAME = "marketplace_name"
    PAN_AVAILABLE = "pan_available"
    AADHAAR_AVAILABLE = "aadhaar_available"
    AADHAAR_MOBILE_LINKED = "aadhaar_mobile_linked"
    EXISTING_GST_REGISTRATION = "existing_gst_registration"
    REGISTRATIONS_SAME_PAN_IN_STATE = "registrations_same_pan_in_state"
    B2B_MONTHLY_OUTPUT_TAX = "b2b_monthly_output_tax"
    PREMISES_STATUS = "premises_status"


class FactKind(StrEnum):
    TEXT = "text"
    MONEY = "money"
    COUNT = "count"
    PERCENTAGE = "percentage"
    BOOLEAN = "boolean"
    CHOICE = "choice"
    TEXT_LIST = "text_list"
    HSN = "hsn"


class FactValidationError(ValueError):
    pass


_HSN_PATTERN = re.compile(r"^\d{2}(\d{2}){0,3}$")


@dataclass(frozen=True)
class FactSpec:
    name: FactName
    label: str
    kind: FactKind
    priority: int
    choices: tuple[str, ...] = field(default_factory=tuple)

    @property
    def enumerable(self) -> bool:
        return self.kind in (FactKind.BOOLEAN, FactKind.CHOICE)

    @property
    def domain(self) -> tuple[Any, ...]:
        if self.kind is FactKind.BOOLEAN:
            return (True, False)
        if self.kind is FactKind.CHOICE:
            return self.choices
        return ()

    def normalize(self, value: Any) -> Any:
        if value is None:
            raise FactValidationError(f"{self.name}: value is required")
        handler = getattr(self, f"_normalize_{self.kind.value}")
        return handler(value)

    def _normalize_text(self, value: Any) -> str:
        if not isinstance(value, str) or not value.strip():
            raise FactValidationError(f"{self.name}: expected non-empty text")
        return " ".join(value.split())

    def _normalize_money(self, value: Any) -> int:
        return self._non_negative_int(value)

    def _normalize_count(self, value: Any) -> int:
        return self._non_negative_int(value)

    def _normalize_percentage(self, value: Any) -> int:
        number = self._non_negative_int(value)
        if number > 100:
            raise FactValidationError(f"{self.name}: percentage must be between 0 and 100")
        return number

    def _normalize_boolean(self, value: Any) -> bool:
        if isinstance(value, bool):
            return value
        raise FactValidationError(f"{self.name}: expected true or false")

    def _normalize_choice(self, value: Any) -> str:
        if not isinstance(value, str):
            raise FactValidationError(f"{self.name}: expected one of {', '.join(self.choices)}")
        lowered = value.strip().lower()
        if lowered not in self.choices:
            raise FactValidationError(f"{self.name}: expected one of {', '.join(self.choices)}")
        return lowered

    def _normalize_text_list(self, value: Any) -> list[str]:
        if not isinstance(value, list | tuple) or not all(isinstance(item, str) for item in value):
            raise FactValidationError(f"{self.name}: expected a list of text values")
        cleaned = [" ".join(item.split()) for item in value if item.strip()]
        return sorted(set(cleaned))

    def _normalize_hsn(self, value: Any) -> str:
        if isinstance(value, int) and not isinstance(value, bool):
            value = str(value)
        if not isinstance(value, str):
            raise FactValidationError(f"{self.name}: expected an HSN code")
        compact = re.sub(r"[\s.\-]", "", value)
        if not compact:
            raise FactValidationError(f"{self.name}: expected an HSN code")
        return compact

    def _non_negative_int(self, value: Any) -> int:
        if isinstance(value, bool):
            raise FactValidationError(f"{self.name}: expected a number")
        if isinstance(value, int):
            number = value
        elif isinstance(value, float) and value.is_integer():
            number = int(value)
        elif isinstance(value, float):
            number = round(value)
        elif isinstance(value, str) and re.fullmatch(r"\d+", value.replace(",", "").strip()):
            number = int(value.replace(",", "").strip())
        else:
            raise FactValidationError(f"{self.name}: expected a number")
        if number < 0:
            raise FactValidationError(f"{self.name}: value cannot be negative")
        return number


def is_valid_hsn(code: str) -> bool:
    return bool(_HSN_PATTERN.fullmatch(code))


_SPECS: tuple[FactSpec, ...] = (
    FactSpec(FactName.STATE, "Business location (State)", FactKind.TEXT, 10),
    FactSpec(
        FactName.SUPPLY_CATEGORY,
        "Goods or services",
        FactKind.CHOICE,
        20,
        ("goods", "services", "job_work", "mixed"),
    ),
    FactSpec(FactName.INTER_STATE_SALES, "Inter-State sales", FactKind.BOOLEAN, 30),
    FactSpec(FactName.ECOMMERCE_SALES, "E-commerce sales", FactKind.BOOLEAN, 35),
    FactSpec(FactName.ANNUAL_TURNOVER, "Annual aggregate turnover", FactKind.MONEY, 40),
    FactSpec(
        FactName.MANUFACTURING_METHOD,
        "Manufacturing method",
        FactKind.CHOICE,
        50,
        ("handmade", "machine", "mixed"),
    ),
    FactSpec(
        FactName.HANDMADE_PERCENTAGE,
        "Share of goods predominantly made by hand",
        FactKind.PERCENTAGE,
        55,
    ),
    FactSpec(FactName.PRODUCT_CATEGORY, "Product category", FactKind.TEXT, 60),
    FactSpec(FactName.HSN_CODE, "HSN code", FactKind.HSN, 65),
    FactSpec(
        FactName.REGISTRATIONS_SAME_PAN_IN_STATE,
        "GST registrations under the same PAN in the State",
        FactKind.COUNT,
        70,
    ),
    FactSpec(
        FactName.B2B_MONTHLY_OUTPUT_TAX,
        "Monthly output tax on B2B supplies",
        FactKind.MONEY,
        75,
    ),
    FactSpec(FactName.PAN_AVAILABLE, "PAN available", FactKind.BOOLEAN, 80),
    FactSpec(FactName.AADHAAR_AVAILABLE, "Aadhaar available", FactKind.BOOLEAN, 85),
    FactSpec(FactName.AADHAAR_MOBILE_LINKED, "Aadhaar linked to mobile", FactKind.BOOLEAN, 86),
    FactSpec(
        FactName.PREMISES_STATUS,
        "Premises ownership or rental status",
        FactKind.CHOICE,
        90,
        ("owned", "rented", "consent", "shared"),
    ),
    FactSpec(FactName.BUSINESS_NAME, "Business name", FactKind.TEXT, 100),
    FactSpec(FactName.OWNER_NAME, "Owner name", FactKind.TEXT, 101),
    FactSpec(FactName.DISTRICT, "District", FactKind.TEXT, 102),
    FactSpec(FactName.BUSINESS_TYPE, "Business type", FactKind.TEXT, 103),
    FactSpec(FactName.INTRA_STATE_SALES, "Intra-State sales", FactKind.BOOLEAN, 104),
    FactSpec(
        FactName.INTER_STATE_DESTINATIONS,
        "Inter-State destinations",
        FactKind.TEXT_LIST,
        105,
    ),
    FactSpec(FactName.MARKETPLACE_NAME, "Marketplace name", FactKind.TEXT_LIST, 106),
    FactSpec(
        FactName.EXISTING_GST_REGISTRATION,
        "Existing GST registration",
        FactKind.BOOLEAN,
        107,
    ),
)

FACT_CATALOG: dict[FactName, FactSpec] = {spec.name: spec for spec in _SPECS}


def fact_spec(name: FactName | str) -> FactSpec:
    try:
        return FACT_CATALOG[FactName(name)]
    except ValueError as exc:
        raise FactValidationError(f"Unknown fact: {name}") from exc
