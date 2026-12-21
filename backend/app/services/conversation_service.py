from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from typing import Any

from app.application.service import availability
from app.core.errors import NotFoundError, UnprocessableError
from app.core.redaction import redact_text
from app.documents.checklist import ChecklistEvaluator, UploadedDocument, load_checklist
from app.domain.catalog import FACT_CATALOG, FactName, FactValidationError, fact_spec
from app.domain.decision import ConflictObservation
from app.domain.facts import FactRecord, FactSheet, FactStatus, SourceType
from app.engine import evaluate_gst_pathway
from app.engine.rulebook import Rulebook
from app.extraction import ExtractedFact, KnownFacts, RuleBasedExtractor
from app.schemas.conversation import (
    CapturedFact,
    FactCatalog,
    FactCatalogEntry,
    FactView,
    HsnSuggestion,
    InputMode,
    QuestionPrompt,
    RejectedFact,
    SessionView,
    SpeechMeta,
    TurnKind,
    TurnResponse,
    TurnSummary,
    UnderstandingMeta,
)
from app.schemas.documents import DocumentView
from app.schemas.gst import ObservationInput
from app.services.session_store import ConversationSession, SessionStore
from app.understanding import HybridExtractor, Understanding

INDIA_TIME = timezone(timedelta(hours=5, minutes=30))
CORE_PRIORITY_LIMIT = 100
MANUAL_EDIT_STATEMENT = "Corrected by the user in the fact panel."
CONFLICT_RESOLUTION_STATEMENT = "Chosen by the user to resolve conflicting values."
ANSWER_STATEMENT = "Selected by the user from the suggested answers."


def india_today() -> date:
    return datetime.now(INDIA_TIME).date()


class ConversationService:
    def __init__(
        self,
        rulebook: Rulebook,
        store: SessionStore,
        *,
        max_turns: int = 200,
        understanding: HybridExtractor | None = None,
        checklist: ChecklistEvaluator | None = None,
        max_documents: int = 12,
        today: Any = india_today,
    ) -> None:
        self.rulebook = rulebook
        self.store = store
        self.max_turns = max_turns
        self.checklist = checklist or ChecklistEvaluator(load_checklist())
        self.max_documents = max_documents
        self.understanding = understanding or HybridExtractor(RuleBasedExtractor(rulebook), None, "off")
        self._today = today

    def start(self, sheet: FactSheet | None = None) -> SessionView:
        session = self.store.create()
        with session.lock:
            if sheet is not None:
                session.sheet = sheet
            self._evaluate(session)
            return self._view(session)

    def expected_fact(self, session_id: str) -> FactName | None:
        session = self.store.get(session_id)
        with session.lock:
            question = self._question(session)
            return question.fact if question else None

    def view(self, session_id: str) -> SessionView:
        session = self.store.get(session_id)
        with session.lock:
            if session.decision is None:
                self._evaluate(session)
            return self._view(session)

    def end(self, session_id: str) -> None:
        self.store.delete(session_id)

    def ensure(self, session_id: str) -> None:
        self.store.get(session_id)

    def send_message(
        self,
        session_id: str,
        text: str,
        input_mode: InputMode,
        speech: SpeechMeta | None = None,
        language: str | None = None,
    ) -> TurnResponse:
        session = self.store.get(session_id)
        with session.lock:
            self._guard_turns(session)
            expected = self._expected_fact(session)
            known = self._known_facts(session.sheet)
        understood = self.understanding.extract(text, expected=expected, known=known, language=language)
        with session.lock:
            self._guard_turns(session)
            statement = redact_text(" ".join(text.split()))
            source = SourceType.SPOKEN if input_mode is InputMode.SPOKEN else SourceType.TYPED
            ceiling = speech.confidence if speech is not None else None
            captured, rejected = self._apply_extracted(
                session.sheet, understood.result.facts, source, statement, ceiling
            )
            turn = TurnSummary(
                id=session.next_turn_id(),
                kind=TurnKind.MESSAGE,
                input_mode=input_mode,
                text=statement,
                speech=speech,
                understanding=_understanding_meta(understood),
                captured=captured,
                rejected=rejected,
                understood=bool(captured),
                at=self.store.now(),
            )
            return self._finish(session, turn)

    def answer(self, session_id: str, fact: FactName, value: Any, declared_unknown: bool) -> TurnResponse:
        session = self.store.get(session_id)
        with session.lock:
            self._guard_turns(session)
            sheet = session.sheet
            try:
                if declared_unknown:
                    record = sheet.observe(
                        fact,
                        declared_unknown=True,
                        source_type=SourceType.TYPED,
                        original_statement=ANSWER_STATEMENT,
                    )
                elif sheet.status(fact) is FactStatus.CONFLICTING:
                    record = sheet.edit(fact, value, original_statement=CONFLICT_RESOLUTION_STATEMENT)
                else:
                    record = sheet.observe(
                        fact,
                        value,
                        source_type=SourceType.TYPED,
                        original_statement=ANSWER_STATEMENT,
                    )
            except FactValidationError as exc:
                raise UnprocessableError(str(exc)) from exc
            turn = TurnSummary(
                id=session.next_turn_id(),
                kind=TurnKind.ANSWER,
                input_mode=InputMode.TYPED,
                captured=[_captured(record)],
                understood=True,
                at=self.store.now(),
            )
            return self._finish(session, turn)

    def edit(self, session_id: str, fact: FactName, value: Any) -> TurnResponse:
        session = self.store.get(session_id)
        with session.lock:
            self._guard_turns(session)
            try:
                record = session.sheet.edit(fact, value, original_statement=MANUAL_EDIT_STATEMENT)
            except FactValidationError as exc:
                raise UnprocessableError(str(exc)) from exc
            turn = TurnSummary(
                id=session.next_turn_id(),
                kind=TurnKind.EDIT,
                captured=[_captured(record)],
                understood=True,
                at=self.store.now(),
            )
            return self._finish(session, turn)

    def observe(self, session_id: str, observation: ObservationInput) -> TurnResponse:
        session = self.store.get(session_id)
        with session.lock:
            self._guard_turns(session)
            try:
                record = session.sheet.observe(
                    observation.fact,
                    observation.value,
                    source_type=observation.source_type,
                    original_statement=redact_text(observation.original_statement or "") or None,
                    source_reference=observation.source_reference,
                    confidence=observation.confidence,
                    candidates=observation.candidates or None,
                    declared_unknown=observation.declared_unknown,
                )
            except FactValidationError as exc:
                raise UnprocessableError(str(exc)) from exc
            turn = TurnSummary(
                id=session.next_turn_id(),
                kind=TurnKind.OBSERVATION,
                captured=[_captured(record)],
                understood=True,
                at=self.store.now(),
            )
            return self._finish(session, turn)

    def attach_document(self, session_id: str, document: DocumentView) -> SessionView:
        session = self.store.get(session_id)
        with session.lock:
            if len(session.documents) >= self.max_documents:
                raise UnprocessableError(f"An assessment can hold at most {self.max_documents} documents.")
            session.documents.append(document)
            self.store.touch(session)
            return self._view(session)

    def apply_document(self, session_id: str, document_id: str, facts: list[FactName] | None) -> TurnResponse:
        session = self.store.get(session_id)
        with session.lock:
            self._guard_turns(session)
            document = self._document(session, document_id)
            wanted = set(facts) if facts is not None else None
            captured: list[CapturedFact] = []
            rejected: list[RejectedFact] = []
            updated = []
            for item in document.facts:
                selected = not item.applied and (wanted is None or item.fact in wanted)
                if selected:
                    try:
                        record = session.sheet.observe(
                            item.fact,
                            item.value,
                            source_type=SourceType.DOCUMENT,
                            source_reference=f"document:{document.id}",
                            original_statement=redact_text(f"{document.label}: {item.evidence}"),
                            confidence=item.confidence,
                        )
                    except FactValidationError as exc:
                        rejected.append(RejectedFact(fact=item.fact, reason=str(exc)))
                    else:
                        captured.append(_captured(record, "document"))
                        item = item.model_copy(update={"applied": True})
                updated.append(item)
            if not captured and not rejected:
                raise UnprocessableError("There is nothing new to add from this document.")
            index = session.documents.index(document)
            session.documents[index] = document.model_copy(update={"facts": updated})
            turn = TurnSummary(
                id=session.next_turn_id(),
                kind=TurnKind.DOCUMENT,
                document_id=document.id,
                text=document.label,
                captured=captured,
                rejected=rejected,
                understood=bool(captured),
                at=self.store.now(),
            )
            return self._finish(session, turn)

    def discard_document(self, session_id: str, document_id: str) -> SessionView:
        session = self.store.get(session_id)
        with session.lock:
            session.documents.remove(self._document(session, document_id))
            self.store.touch(session)
            return self._view(session)

    @staticmethod
    def _document(session: ConversationSession, document_id: str) -> DocumentView:
        for document in session.documents:
            if document.id == document_id:
                return document
        raise NotFoundError("Document not found in this assessment.")

    def catalog(self) -> FactCatalog:
        return FactCatalog(
            facts=[
                FactCatalogEntry(
                    name=spec.name,
                    label=spec.label,
                    kind=spec.kind,
                    choices=list(spec.choices),
                    priority=spec.priority,
                    core=spec.priority < CORE_PRIORITY_LIMIT,
                )
                for spec in sorted(FACT_CATALOG.values(), key=lambda s: s.priority)
            ],
            states=list(self.rulebook.states.canonical),
        )

    def _guard_turns(self, session: ConversationSession) -> None:
        if len(session.turns) >= self.max_turns:
            raise UnprocessableError("This assessment has reached its turn limit. Please start a new one.")

    def _finish(self, session: ConversationSession, turn: TurnSummary) -> TurnResponse:
        session.turns.append(turn)
        self.store.touch(session)
        self._evaluate(session)
        return TurnResponse(turn=turn, session=self._view(session))

    def _evaluate(self, session: ConversationSession) -> None:
        session.decision = evaluate_gst_pathway(session.sheet, as_of=self._today(), rulebook=self.rulebook)

    def _apply_extracted(
        self,
        sheet: FactSheet,
        facts: tuple[ExtractedFact, ...],
        source: SourceType,
        statement: str,
        confidence_ceiling: float | None = None,
    ) -> tuple[list[CapturedFact], list[RejectedFact]]:
        captured: list[CapturedFact] = []
        rejected: list[RejectedFact] = []
        for item in facts:
            uncapped = confidence_ceiling is None or getattr(item, "closed_set", False)
            confidence = item.confidence if uncapped else min(item.confidence, confidence_ceiling)
            try:
                record = sheet.observe(
                    item.fact,
                    item.value,
                    source_type=source,
                    original_statement=statement,
                    confidence=confidence,
                    candidates=list(item.candidates) or None,
                    declared_unknown=item.declared_unknown,
                )
            except FactValidationError as exc:
                rejected.append(RejectedFact(fact=item.fact, reason=str(exc)))
                continue
            captured.append(_captured(record, item.method))
        return captured, rejected

    def _known_facts(self, sheet: FactSheet) -> KnownFacts:
        raw_state = sheet.value(FactName.STATE)
        state = self.rulebook.canonical_state(raw_state) if isinstance(raw_state, str) else None
        destinations = sheet.value(FactName.INTER_STATE_DESTINATIONS) or []
        return KnownFacts(state=state, destinations=tuple(destinations))

    def _expected_fact(self, session: ConversationSession) -> FactName | None:
        question = self._question(session)
        return question.fact if question else None

    def _question(self, session: ConversationSession) -> QuestionPrompt | None:
        sheet = session.sheet
        conflicts = sheet.conflicts()
        if conflicts:
            record = sorted(conflicts, key=lambda r: fact_spec(r.name).priority)[0]
            return self._prompt(sheet, record.name, "conflict")
        decision = session.decision
        if decision is None or decision.next_question is None:
            return None
        reason = next(
            (q.reason for q in decision.open_questions if q.fact is decision.next_question),
            "missing",
        )
        return self._prompt(sheet, decision.next_question, reason)

    def _prompt(self, sheet: FactSheet, fact: FactName, reason: str) -> QuestionPrompt:
        spec = fact_spec(fact)
        record = sheet.record(fact)
        suggestion = None
        if fact is FactName.HSN_CODE:
            product = sheet.value(FactName.PRODUCT_CATEGORY)
            item = self.rulebook.match_handicraft(product) if isinstance(product, str) else None
            if item is not None:
                suggestion = HsnSuggestion(
                    hsn=item.hsn,
                    description=item.description,
                    rate_percent=item.total_rate_percent,
                )
        return QuestionPrompt(
            fact=fact,
            reason=reason,
            kind=spec.kind,
            label=spec.label,
            choices=list(spec.choices),
            candidates=list(record.candidates),
            suggestion=suggestion,
        )

    def _view(self, session: ConversationSession) -> SessionView:
        decision = session.decision
        if decision is None:
            raise RuntimeError("Session has not been evaluated")
        facts = [
            fact_view(session.sheet.record(spec.name))
            for spec in sorted(FACT_CATALOG.values(), key=lambda s: s.priority)
            if spec.priority < CORE_PRIORITY_LIMIT or session.sheet.status(spec.name) is not FactStatus.PENDING
        ]
        return SessionView(
            id=session.id,
            created_at=session.created_at,
            updated_at=session.updated_at,
            expires_at=self.store.expires_at(session),
            facts=facts,
            decision=decision,
            question=self._question(session),
            turns=list(session.turns),
            documents=list(session.documents),
            checklist=self.checklist.evaluate(
                session.sheet,
                decision,
                [
                    UploadedDocument(id=document.id, document_type=document.document_type, status=document.status)
                    for document in session.documents
                ],
            ),
            application_available=availability(decision) == "ready",
        )


def _understanding_meta(understood: Understanding) -> UnderstandingMeta | None:
    usage = understood.llm
    if usage is None:
        return None
    return UnderstandingMeta(
        model=usage.model,
        latency_ms=usage.latency_ms,
        input_tokens=usage.input_tokens,
        output_tokens=usage.output_tokens,
        error=usage.error,
        dropped=list(usage.dropped),
    )


def _captured(record: FactRecord, method: str = "rules") -> CapturedFact:
    return CapturedFact(
        fact=record.name,
        kind=fact_spec(record.name).kind,
        method=method,
        value=record.value,
        status=record.status,
        confidence=record.confidence,
        declared_unknown=record.declared_unknown,
        candidates=list(record.candidates),
    )


def fact_view(record: FactRecord) -> FactView:
    spec = fact_spec(record.name)
    return FactView(
        name=record.name,
        label=spec.label,
        kind=spec.kind,
        choices=list(spec.choices),
        core=spec.priority < CORE_PRIORITY_LIMIT,
        status=record.status,
        value=record.value,
        candidates=list(record.candidates),
        confidence=record.confidence,
        source_type=record.source_type,
        source_reference=record.source_reference,
        original_statement=record.original_statement,
        declared_unknown=record.declared_unknown,
        conflicting=[
            ConflictObservation(
                value=o.value,
                source_type=o.source_type,
                source_reference=o.source_reference,
                original_statement=o.original_statement,
            )
            for o in record.conflicting_observations
        ],
    )
