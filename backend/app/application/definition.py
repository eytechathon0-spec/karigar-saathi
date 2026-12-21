from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, model_validator

DEFAULT_FORM_PATH = Path(__file__).resolve().parents[2] / "rules" / "forms" / "reg01_proprietorship.yaml"

FieldKind = Literal[
    "text",
    "name",
    "pan",
    "email",
    "mobile",
    "landline",
    "pin",
    "date",
    "birth_date",
    "choice",
    "multi",
    "yesno",
    "state",
    "aadhaar_last4",
    "account_last4",
    "ifsc",
    "hsn",
    "hsn_list",
    "sac",
    "fixed",
    "option",
]

Derivation = Literal["state", "district", "constitution", "designation", "signatory", "signing_method"]
PrefillDerivation = Literal["reason", "activities", "first_name", "middle_name", "last_name", "sac"]


class FormSource(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str
    clause: str
    url: str
    kind: Literal["official", "secondary"]


class Option(BaseModel):
    model_config = ConfigDict(extra="forbid")

    value: str
    label: str


class Condition(BaseModel):
    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    field: str | None = None
    fact: str | None = None
    equals: str | None = None
    in_: list[str] | None = Field(default=None, alias="in")
    not_in: list[str] | None = None
    in_list: str | None = None

    @model_validator(mode="after")
    def _one_subject(self) -> Condition:
        if (self.field is None) == (self.fact is None):
            raise ValueError("A condition needs exactly one of field or fact")
        if sum(item is not None for item in (self.equals, self.in_, self.not_in, self.in_list)) != 1:
            raise ValueError("A condition needs exactly one test")
        return self


class Prefill(BaseModel):
    model_config = ConfigDict(extra="forbid")

    fact: str | None = None
    map: dict[str, str] | None = None
    field: str | None = None
    document: str | None = None
    derive: PrefillDerivation | None = None
    default: str | None = None


class FormField(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    label: str
    kind: FieldKind
    required: bool = False
    sensitive: bool = False
    note: str | None = None
    source: str
    options: list[Option] = Field(default_factory=list)
    prefill: Prefill | None = None
    derive: Derivation | None = None
    option_id: str | None = None
    show_when: Condition | None = None
    required_when: Condition | None = None

    @model_validator(mode="after")
    def _consistent(self) -> FormField:
        if self.kind in ("choice", "multi") and not self.options:
            raise ValueError(f"{self.id}: a {self.kind} field needs options")
        if self.kind == "fixed" and self.derive is None:
            raise ValueError(f"{self.id}: a fixed field needs a derivation")
        if self.kind == "option" and self.option_id is None:
            raise ValueError(f"{self.id}: an option field needs option_id")
        return self


class FormSection(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    title: str
    form_ref: str
    optional_section: bool = False
    fields: list[FormField]


class FormDefinition(BaseModel):
    model_config = ConfigDict(extra="forbid")

    version: str
    last_reviewed: date
    form: str
    constitution: str
    description: str
    sources: dict[str, FormSource]
    electricity_number_states: list[str] = Field(default_factory=list)
    sections: list[FormSection]

    @model_validator(mode="after")
    def _references(self) -> FormDefinition:
        ids = [field.id for field in self.fields()]
        if len(ids) != len(set(ids)):
            raise ValueError("Duplicate field ids in the form definition")
        known = set(ids)
        lists = {"electricity_number_states": self.electricity_number_states}
        for field in self.fields():
            if field.source not in self.sources:
                raise ValueError(f"{field.id}: unknown source {field.source}")
            for condition in (field.show_when, field.required_when):
                if condition is None:
                    continue
                if condition.field is not None and condition.field not in known:
                    raise ValueError(f"{field.id}: condition refers to unknown field {condition.field}")
                if condition.in_list is not None and condition.in_list not in lists:
                    raise ValueError(f"{field.id}: unknown list {condition.in_list}")
            if field.prefill and field.prefill.field is not None and field.prefill.field not in known:
                raise ValueError(f"{field.id}: prefill refers to unknown field {field.prefill.field}")
        return self

    def fields(self) -> list[FormField]:
        return [field for section in self.sections for field in section.fields]

    def field(self, field_id: str) -> FormField | None:
        return next((field for field in self.fields() if field.id == field_id), None)

    def named_list(self, name: str) -> list[str]:
        if name == "electricity_number_states":
            return self.electricity_number_states
        return []


def load_form(path: Path | str = DEFAULT_FORM_PATH) -> FormDefinition:
    data: Any = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    return FormDefinition.model_validate(data)
