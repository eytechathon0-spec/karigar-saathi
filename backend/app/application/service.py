from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from typing import Any, cast

from app.application.definition import Condition, FormDefinition, FormField, load_form
from app.application.models import (
    ApplicationFieldView,
    ApplicationOption,
    ApplicationSectionView,
    ApplicationSource,
    ApplicationUpdateResponse,
    ApplicationView,
    Availability,
    FieldProblem,
    Origin,
    SpokenFieldValue,
)
from app.application.values import FieldValueError, check_value, from_speech, mask
from app.core.errors import ConflictError, NotFoundError
from app.domain.catalog import FactName
from app.domain.decision import DecisionStatus, GSTDecision, Verdict
from app.domain.facts import FactStatus
from app.services.session_store import ConversationSession, FormEntry, SessionStore

FIXED_TEXT = {
    "constitution": "Proprietorship",
    "designation": "Proprietor",
    "signatory": "The proprietor (you)",
    "signing_method": "By you on the GST portal with an OTP (EVC). Karigar Saathi never submits it.",
}
OPEN_VERDICTS = (Verdict.APPLICABLE, Verdict.CONDITIONAL)
NOT_AVAILABLE_MESSAGE = {
    "incomplete": "Finish the questions first. The application opens once the result shows you need to register.",
    "not_required": "On your answers GST registration is not required, so there is no application to prepare.",
    "review": "A tax professional should review your case before an application is prepared.",
}


@dataclass(frozen=True)
class Resolved:
    value: Any
    origin: Origin | None


@dataclass(frozen=True)
class DraftRow:
    id: str
    label: str
    value: str
    origin: Origin | None
    state: str
    required: bool
    note: str | None


@dataclass(frozen=True)
class DraftSection:
    title: str
    form_ref: str
    rows: list[DraftRow]


@dataclass(frozen=True)
class ApplicationDraft:
    form: str
    version: str
    pathway_label: str
    registration_explanation: str
    sections: list[DraftSection]
    missing: list[str]
    complete: bool
    required_total: int
    required_filled: int
    sources: list[ApplicationSource]
    ruleset_version: str


class _Context:
    def __init__(self, session: ConversationSession, decision: GSTDecision) -> None:
        self.session = session
        self.decision = decision

    def fact(self, name: str) -> Any:
        try:
            fact = FactName(name)
        except ValueError:
            return None
        if self.session.sheet.status(fact) is not FactStatus.CONFIRMED:
            return None
        return self.session.sheet.value(fact)

    def document_field(self, key: str) -> Any:
        for document in reversed(self.session.documents):
            if document.status == "unreadable":
                continue
            for item in document.fields:
                if item.key == key and item.value:
                    return item.value
        return None

    def option(self, option_id: str):
        return next((option for option in self.decision.options if option.id == option_id), None)


def availability(decision: GSTDecision | None) -> Availability:
    if decision is None or decision.status is DecisionStatus.INCOMPLETE:
        return "incomplete"
    if decision.status is DecisionStatus.HUMAN_REVIEW:
        return "review"
    if decision.registration.verdict is Verdict.APPLICABLE:
        return "ready"
    if decision.registration.verdict is Verdict.NOT_APPLICABLE:
        return "not_required"
    return "review"


class ApplicationService:
    def __init__(
        self,
        store: SessionStore,
        states: list[str],
        today: Callable[[], date],
        definition: FormDefinition | None = None,
    ) -> None:
        self.store = store
        self.states = states
        self.definition = definition or load_form()
        self._today = today

    def view(self, session_id: str) -> ApplicationView:
        session = self.store.get(session_id)
        with session.lock:
            return self._view(session)

    def update(self, session_id: str, values: dict[str, Any], spoken: list[str]) -> ApplicationUpdateResponse:
        session = self.store.get(session_id)
        with session.lock:
            decision = self._ready_decision(session)
            context = _Context(session, decision)
            resolved = self._resolve(context)
            errors: list[FieldProblem] = []
            for field_id, raw in values.items():
                field = self.definition.field(field_id)
                if field is None:
                    errors.append(FieldProblem(field=field_id, code="unknown_field", message="Unknown detail."))
                    continue
                if not self._editable(field, context) or not self._visible(field, context, resolved):
                    errors.append(
                        FieldProblem(field=field_id, code="read_only", message="This detail is filled in for you.")
                    )
                    continue
                if raw is None or (isinstance(raw, str | list) and not raw):
                    session.application[field_id] = FormEntry(value=None, origin="you")
                    continue
                try:
                    checked = check_value(field, raw, today=self._today(), states=self.states)
                except FieldValueError as exc:
                    errors.append(
                        FieldProblem(
                            field=field_id,
                            code=exc.code,
                            message=exc.message,
                            suggestion=self._english(field, raw) if exc.code == "use_english" else None,
                        )
                    )
                    continue
                origin = "spoken" if field_id in spoken else "you"
                session.application[field_id] = FormEntry(value=checked.value, origin=origin)
            self.store.touch(session)
            return ApplicationUpdateResponse(application=self._view(session), errors=errors)

    def from_speech(self, session_id: str, field_id: str, transcript: str) -> SpokenFieldValue:
        session = self.store.get(session_id)
        with session.lock:
            decision = self._ready_decision(session)
            field = self.definition.field(field_id)
            if field is None or not self._editable(field, _Context(session, decision)):
                raise NotFoundError("This detail cannot be filled by voice.")
        candidate = from_speech(field, transcript)
        try:
            checked = check_value(field, candidate, today=self._today(), states=self.states)
        except FieldValueError as exc:
            return SpokenFieldValue(
                field=field_id,
                transcript=transcript,
                value=candidate,
                error=FieldProblem(field=field_id, code=exc.code, message=exc.message),
            )
        return SpokenFieldValue(
            field=field_id,
            transcript=transcript,
            value=checked.value,
            display=self._display(field, checked.value),
        )

    def _english(self, field: FormField, raw: Any) -> str | None:
        try:
            return str(check_value(field, from_speech(field, str(raw)), today=self._today(), states=self.states).value)
        except FieldValueError:
            return None

    def speech_field(self, field_id: str) -> FormField:
        field = self.definition.field(field_id)
        if field is None or field.kind in ("fixed",):
            raise NotFoundError("This detail cannot be filled by voice.")
        return field

    def draft(self, session_id: str) -> ApplicationDraft:
        session = self.store.get(session_id)
        with session.lock:
            decision = self._ready_decision(session)
            context = _Context(session, decision)
            resolved = self._resolve(context)
            view = self._build(context, resolved)
            sections = []
            for section_view in view.sections:
                rows = []
                for field_view in section_view.fields:
                    field = self.definition.field(field_view.id)
                    assert field is not None
                    value = resolved[field.id].value
                    shown = self._display(field, value, reveal=field.kind == "pan")
                    rows.append(
                        DraftRow(
                            id=field.id,
                            label=field.label,
                            value=shown or "",
                            origin=field_view.origin,
                            state=field_view.state,
                            required=field_view.required,
                            note=field_view.note if field_view.state in ("missing", "problem", "fixed") else None,
                        )
                    )
                sections.append(DraftSection(title=section_view.title, form_ref=section_view.form_ref, rows=rows))
            labels = {field.id: field.label for field in self.definition.fields()}
            return ApplicationDraft(
                form=self.definition.form,
                version=self.definition.version,
                pathway_label=decision.pathway_label or "GST registration required",
                registration_explanation=decision.registration.explanation,
                sections=sections,
                missing=[labels[item] for item in view.missing],
                complete=view.complete,
                required_total=view.required_total,
                required_filled=view.required_filled,
                sources=view.sources,
                ruleset_version=decision.ruleset_version,
            )

    def _ready_decision(self, session: ConversationSession) -> GSTDecision:
        state = availability(session.decision)
        if state != "ready" or session.decision is None:
            raise ConflictError(NOT_AVAILABLE_MESSAGE.get(state, NOT_AVAILABLE_MESSAGE["review"]))
        return session.decision

    def _view(self, session: ConversationSession) -> ApplicationView:
        state = availability(session.decision)
        if state != "ready" or session.decision is None:
            return ApplicationView(
                available=False,
                availability=state,
                form=self.definition.form,
                version=self.definition.version,
                sources=self._sources(),
            )
        context = _Context(session, session.decision)
        return self._build(context, self._resolve(context))

    def _sources(self) -> list[ApplicationSource]:
        return [
            ApplicationSource(id=key, title=source.title, clause=source.clause, url=source.url, kind=source.kind)
            for key, source in self.definition.sources.items()
        ]

    def _editable(self, field: FormField, context: _Context) -> bool:
        if field.kind == "fixed":
            return False
        if field.kind == "option":
            option = context.option(field.option_id or "")
            return option is not None and option.verdict in OPEN_VERDICTS
        return True

    def _test(self, condition: Condition, context: _Context, resolved: dict[str, Resolved]) -> bool:
        value = resolved[condition.field].value if condition.field else context.fact(condition.fact or "")
        text = None if value is None else str(value)
        if condition.equals is not None:
            return text == condition.equals
        if condition.in_ is not None:
            return text in condition.in_
        if condition.not_in is not None:
            return text not in condition.not_in
        if condition.in_list is not None:
            return text in self.definition.named_list(condition.in_list)
        return False

    def _visible(self, field: FormField, context: _Context, resolved: dict[str, Resolved]) -> bool:
        return field.show_when is None or self._test(field.show_when, context, resolved)

    def _required(self, field: FormField, context: _Context, resolved: dict[str, Resolved]) -> bool:
        if field.kind == "fixed":
            return False
        if field.kind == "option" and not self._editable(field, context):
            return False
        if field.required:
            return True
        return field.required_when is not None and self._test(field.required_when, context, resolved)

    def _resolve(self, context: _Context) -> dict[str, Resolved]:
        resolved: dict[str, Resolved] = {}
        entries = context.session.application
        for field in self.definition.fields():
            if field.kind == "fixed":
                resolved[field.id] = Resolved(self._derive(field.derive or "", context, resolved), "derived")
                continue
            if field.kind == "option" and not self._editable(field, context):
                resolved[field.id] = Resolved("no", "rulebook")
                continue
            entry = entries.get(field.id)
            if entry is not None:
                origin = cast(Origin, entry.origin) if entry.value is not None else None
                resolved[field.id] = Resolved(entry.value, origin)
                continue
            resolved[field.id] = self._prefill(field, context, resolved)
        return resolved

    def _derive(self, name: str, context: _Context, resolved: dict[str, Resolved]) -> Any:
        if name == "state":
            return context.fact("state")
        if name == "district":
            district = resolved.get("district")
            return district.value if district else context.fact("district")
        return FIXED_TEXT.get(name)

    def _prefill(self, field: FormField, context: _Context, resolved: dict[str, Resolved]) -> Resolved:
        prefill = field.prefill
        if prefill is None:
            return Resolved(None, None)
        candidate: Any = None
        origin: Origin | None = None
        if prefill.fact:
            value = context.fact(prefill.fact)
            if value is not None:
                key = str(value).lower() if isinstance(value, bool) else str(value)
                candidate = prefill.map.get(key) if prefill.map is not None else value
                origin = "conversation"
        elif prefill.field:
            earlier = resolved.get(prefill.field)
            if earlier is not None and earlier.value is not None:
                candidate, origin = earlier.value, "earlier_answer"
        elif prefill.document:
            value = context.document_field(prefill.document)
            if value is not None:
                candidate, origin = value, "document"
        elif prefill.derive:
            candidate = self._suggest(prefill.derive, context, resolved)
            origin = "suggested" if candidate is not None else None
        elif prefill.default is not None:
            candidate, origin = prefill.default, "suggested"
        if candidate is None:
            return Resolved(None, None)
        try:
            checked = check_value(field, candidate, today=self._today(), states=self.states)
        except FieldValueError:
            return Resolved(None, None)
        return Resolved(checked.value, origin)

    def _suggest(self, name: str, context: _Context, resolved: dict[str, Resolved]) -> Any:
        if name == "reason":
            if context.fact("inter_state_sales") is True:
                return "inter_state_supply"
            if context.fact("ecommerce_sales") is True:
                return "ecommerce"
            return "crossing_threshold"
        if name == "activities":
            supply = context.fact("supply_category")
            picked = []
            if supply in ("goods", "mixed") and context.fact("manufacturing_method") is not None:
                picked.append("factory")
            if supply in ("services", "job_work", "mixed"):
                picked.append("services")
            return picked or None
        if name == "sac":
            return "9988" if context.fact("supply_category") == "job_work" else None
        legal = resolved.get("legal_name")
        words = str(legal.value).split() if legal and legal.value else []
        if not words:
            return None
        if name == "first_name":
            return words[0]
        if name == "last_name":
            return words[-1] if len(words) > 1 else None
        if name == "middle_name":
            return " ".join(words[1:-1]) or None
        return None

    def _display(self, field: FormField, value: Any, *, reveal: bool = False) -> str | None:
        if value is None:
            return None
        if field.kind in ("choice", "multi"):
            labels = {option.value: option.label for option in field.options}
            items = value if isinstance(value, list) else [value]
            return ", ".join(labels.get(str(item), str(item)) for item in items)
        if field.kind in ("yesno", "option"):
            return "Yes" if value == "yes" else "No"
        if field.kind == "hsn_list":
            return ", ".join(value)
        if field.kind in ("date", "birth_date"):
            parsed = date.fromisoformat(str(value))
            return parsed.strftime("%d/%m/%Y")
        if field.sensitive and not reveal:
            return mask(field, value)
        if field.kind in ("aadhaar_last4", "account_last4"):
            return mask(field, value)
        return str(value)

    def _note(self, field: FormField, context: _Context) -> str | None:
        if field.kind != "option":
            return field.note
        option = context.option(field.option_id or "")
        if option is None:
            return "Not evaluated by the rulebook."
        if option.verdict in OPEN_VERDICTS:
            extra = f" {field.note}" if field.note else ""
            return f"You may choose this. {option.explanation}{extra}"
        return f"Not available on your answers: {option.explanation}"

    def _build(self, context: _Context, resolved: dict[str, Resolved]) -> ApplicationView:
        sections: list[ApplicationSectionView] = []
        missing: list[str] = []
        total = filled_total = 0
        for section in self.definition.sections:
            fields = []
            required_total = required_filled = 0
            for field in section.fields:
                if not self._visible(field, context, resolved):
                    continue
                current = resolved[field.id]
                required = self._required(field, context, resolved)
                problem = self._problem(field, resolved)
                editable = self._editable(field, context)
                if not editable:
                    state = "fixed"
                elif problem:
                    state = "problem"
                elif current.value is not None:
                    state = "filled"
                else:
                    state = "missing" if required else "empty"
                if required:
                    required_total += 1
                    if state == "filled":
                        required_filled += 1
                    else:
                        missing.append(field.id)
                options = [ApplicationOption(value=o.value, label=o.label) for o in field.options]
                fields.append(
                    ApplicationFieldView(
                        id=field.id,
                        section=section.id,
                        label=field.label,
                        kind=field.kind,
                        required=required,
                        sensitive=field.sensitive,
                        value=None if field.sensitive else current.value,
                        display=self._display(field, current.value),
                        origin=current.origin if current.value is not None else None,
                        state=state,
                        problem=problem,
                        options=options,
                        note=self._note(field, context),
                        source=field.source,
                    )
                )
            total += required_total
            filled_total += required_filled
            sections.append(
                ApplicationSectionView(
                    id=section.id,
                    title=section.title,
                    form_ref=section.form_ref,
                    optional=section.optional_section,
                    fields=fields,
                    required_total=required_total,
                    required_filled=required_filled,
                    complete=required_filled == required_total,
                )
            )
        return ApplicationView(
            available=True,
            availability="ready",
            form=self.definition.form,
            version=self.definition.version,
            sections=sections,
            required_total=total,
            required_filled=filled_total,
            complete=not missing,
            missing=missing,
            sources=self._sources(),
        )

    def _problem(self, field: FormField, resolved: dict[str, Resolved]) -> str | None:
        if field.id == "aadhaar_auth":
            rule_14a = resolved.get("rule_14a")
            if rule_14a is not None and rule_14a.value == "yes" and resolved[field.id].value == "no":
                return "aadhaar_needed_for_14a"
        return None
