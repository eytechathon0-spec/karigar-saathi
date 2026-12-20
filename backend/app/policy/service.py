from __future__ import annotations

import logging
from collections.abc import Callable
from datetime import date, datetime
from typing import Any

from app.accounts.records import AssessmentRecord, NotificationRecord, PolicyRunRecord, UserRecord
from app.accounts.store import AccountStore
from app.domain.decision import GSTDecision, Verdict
from app.domain.facts import FactSheet
from app.engine import evaluate_gst_pathway
from app.engine.rulebook import Rulebook
from app.policy.scenarios import SCENARIOS, PolicyScenario, apply_scenario

logger = logging.getLogger("karigar_saathi.policy")
ACTIVE = {Verdict.APPLICABLE.value, Verdict.CONDITIONAL.value}


def decision_summary(decision: GSTDecision | dict[str, Any]) -> dict[str, Any]:
    data = decision.model_dump(mode="json") if isinstance(decision, GSTDecision) else decision
    requirements = sorted(r["id"] for r in data.get("requirements") or [] if str(r.get("verdict")) in ACTIVE)
    return {"status": data.get("status"), "pathway": data.get("pathway"), "requirements": requirements}


def _titles(decision: GSTDecision, ids: set[str]) -> list[str]:
    return [r.title for r in decision.requirements if r.id in ids]


class PolicyService:
    def __init__(self, store: AccountStore, clock: Callable[[], datetime], today: Callable[[], date]) -> None:
        self.store = store
        self._clock = clock
        self._today = today

    def _change(
        self,
        assessment: AssessmentRecord,
        before: dict[str, Any],
        after_decision: GSTDecision,
        *,
        title: str,
        summary: str,
        effective_date: date,
        ruleset_before: str,
        ruleset_after: str,
        scenario: str | None,
    ) -> dict[str, Any] | None:
        after = decision_summary(after_decision)
        if before == after:
            return None
        added = set(after["requirements"]) - set(before["requirements"])
        removed = set(before["requirements"]) - set(after["requirements"])
        return {
            "title": title,
            "summary": summary,
            "scenario": scenario,
            "effective_date": effective_date.isoformat(),
            "assessment_title": assessment.title,
            "before": {"status": before["status"], "pathway": before["pathway"]},
            "after": {
                "status": after["status"],
                "pathway": after["pathway"],
                "explanation": after_decision.registration.explanation,
                "citations": [c.model_dump(mode="json") for c in after_decision.registration.citations],
            },
            "added_requirements": _titles(after_decision, added),
            "removed_requirements": sorted(removed),
            "ruleset_before": ruleset_before,
            "ruleset_after": ruleset_after,
        }

    def check_rulebook(self, rulebook: Rulebook) -> PolicyRunRecord:
        now = self._clock()
        last = self.store.last_rulebook_run()
        if last is not None and last.ruleset_after == rulebook.version:
            return last
        run = PolicyRunRecord(
            source="rulebook",
            ruleset_before=last.ruleset_after if last else None,
            ruleset_after=rulebook.version,
            created_at=now,
        )
        if last is not None:
            today = self._today()
            for assessment in self.store.all_assessments():
                run.assessments_checked += 1
                sheet = FactSheet.model_validate(assessment.facts)
                decision = evaluate_gst_pathway(sheet, as_of=today, rulebook=rulebook)
                payload = self._change(
                    assessment,
                    decision_summary(assessment.decision),
                    decision,
                    title="rulebook_update",
                    summary="The GST rulebook was updated and your result changed.",
                    effective_date=today,
                    ruleset_before=assessment.ruleset_version,
                    ruleset_after=rulebook.version,
                    scenario=None,
                )
                self.store.update_decision(assessment.id, decision.model_dump(mode="json"), rulebook.version, now)
                if payload is not None:
                    self.store.add_notification(
                        NotificationRecord(
                            user_id=assessment.user_id,
                            assessment_id=assessment.id,
                            kind="policy_change",
                            demo=False,
                            payload=payload,
                            created_at=now,
                        )
                    )
                    run.notifications_created += 1
        self.store.add_policy_run(run)
        logger.info(
            "rulebook checked",
            extra={
                "ruleset_version": rulebook.version,
                "checked": run.assessments_checked,
                "notified": run.notifications_created,
            },
        )
        return run

    def simulate(self, user: UserRecord, scenario: PolicyScenario, rulebook: Rulebook) -> PolicyRunRecord:
        now = self._clock()
        changed = apply_scenario(rulebook, scenario)
        when = scenario.effective_from
        run = PolicyRunRecord(
            source="demo",
            scenario=scenario.id,
            ruleset_before=rulebook.version,
            ruleset_after=changed.version,
            created_at=now,
        )
        for assessment in self.store.assessments_for(user.id):
            run.assessments_checked += 1
            sheet = FactSheet.model_validate(assessment.facts)
            current = evaluate_gst_pathway(sheet, as_of=when, rulebook=rulebook)
            future = evaluate_gst_pathway(sheet, as_of=when, rulebook=changed)
            payload = self._change(
                assessment,
                decision_summary(current),
                future,
                title=scenario.id,
                summary=scenario.description,
                effective_date=when,
                ruleset_before=rulebook.version,
                ruleset_after=changed.version,
                scenario=scenario.id,
            )
            if payload is None:
                continue
            self.store.add_notification(
                NotificationRecord(
                    user_id=user.id,
                    assessment_id=assessment.id,
                    kind="policy_change",
                    demo=True,
                    payload=payload,
                    created_at=now,
                )
            )
            run.notifications_created += 1
        self.store.add_policy_run(run)
        return run

    @staticmethod
    def scenario(scenario_id: str) -> PolicyScenario | None:
        return SCENARIOS.get(scenario_id)
