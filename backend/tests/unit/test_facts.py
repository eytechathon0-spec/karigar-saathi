from __future__ import annotations

import pytest

from app.domain.catalog import FACT_CATALOG, FactName, FactValidationError
from app.domain.facts import FactSheet, FactStatus, SourceType


def test_every_fact_has_unique_priority_and_label() -> None:
    priorities = [spec.priority for spec in FACT_CATALOG.values()]
    assert len(priorities) == len(set(priorities))
    assert all(spec.label for spec in FACT_CATALOG.values())


def test_live_state_panel_fields_are_all_in_the_catalog() -> None:
    required = {
        "business_name",
        "state",
        "district",
        "business_type",
        "annual_turnover",
        "supply_category",
        "product_category",
        "hsn_code",
        "handmade_percentage",
        "intra_state_sales",
        "inter_state_sales",
        "ecommerce_sales",
        "marketplace_name",
        "pan_available",
        "aadhaar_available",
        "aadhaar_mobile_linked",
        "existing_gst_registration",
        "registrations_same_pan_in_state",
        "b2b_monthly_output_tax",
        "premises_status",
    }
    assert required <= {name.value for name in FACT_CATALOG}


def test_missing_fact_is_pending_not_false() -> None:
    sheet = FactSheet()
    assert sheet.status(FactName.INTER_STATE_SALES) is FactStatus.PENDING
    assert sheet.value(FactName.INTER_STATE_SALES) is None


def test_same_channel_correction_replaces_value_and_keeps_history() -> None:
    sheet = FactSheet()
    sheet.observe("inter_state_sales", False, source_type=SourceType.SPOKEN, original_statement="Sirf Moradabad")
    record = sheet.observe("inter_state_sales", True, source_type=SourceType.SPOKEN, original_statement="Jaipur bhi")
    assert record.status is FactStatus.CONFIRMED
    assert record.value is True
    assert record.original_statement == "Jaipur bhi"
    assert [obs.value for obs in record.history] == [False, True]


def test_spoken_and_document_disagreement_is_a_conflict() -> None:
    sheet = FactSheet()
    sheet.observe("annual_turnover", 1_500_000, source_type=SourceType.SPOKEN)
    record = sheet.observe(
        "annual_turnover", 3_200_000, source_type=SourceType.DOCUMENT, source_reference="sales_register.png"
    )
    assert record.status is FactStatus.CONFLICTING
    assert record.value is None
    assert record.candidates == [1_500_000, 3_200_000]
    assert [o.source_type for o in record.conflicting_observations] == [SourceType.SPOKEN, SourceType.DOCUMENT]
    assert sheet.conflicts() == [record]


def test_money_within_tolerance_agrees_across_channels() -> None:
    sheet = FactSheet()
    sheet.observe("annual_turnover", 1_500_000, source_type=SourceType.SPOKEN)
    record = sheet.observe("annual_turnover", 1_560_000, source_type=SourceType.DOCUMENT)
    assert record.status is FactStatus.CONFIRMED
    assert record.value == 1_560_000


def test_spoken_correction_that_matches_document_resolves_conflict() -> None:
    sheet = FactSheet()
    sheet.observe("annual_turnover", 1_500_000, source_type=SourceType.SPOKEN)
    sheet.observe("annual_turnover", 3_200_000, source_type=SourceType.DOCUMENT)
    record = sheet.observe("annual_turnover", 3_200_000, source_type=SourceType.SPOKEN)
    assert record.status is FactStatus.CONFIRMED
    assert record.value == 3_200_000


def test_manual_edit_resolves_conflict() -> None:
    sheet = FactSheet()
    sheet.observe("annual_turnover", 1_500_000, source_type=SourceType.SPOKEN)
    sheet.observe("annual_turnover", 3_200_000, source_type=SourceType.DOCUMENT)
    record = sheet.edit("annual_turnover", 3_000_000, source_reference="user-confirmed")
    assert record.status is FactStatus.CONFIRMED
    assert record.source_type is SourceType.MANUAL_EDIT
    assert len(record.history) == 3


def test_low_confidence_observation_is_never_confirmed() -> None:
    sheet = FactSheet()
    record = sheet.observe("annual_turnover", 3_200_000, source_type=SourceType.DOCUMENT, confidence=0.4)
    assert record.status is FactStatus.UNCERTAIN
    assert record.candidates == [3_200_000]


def test_low_confidence_observation_does_not_override_confirmed_value() -> None:
    sheet = FactSheet()
    sheet.observe("annual_turnover", 1_500_000, source_type=SourceType.SPOKEN)
    record = sheet.observe("annual_turnover", 3_200_000, source_type=SourceType.DOCUMENT, confidence=0.3)
    assert record.status is FactStatus.CONFIRMED
    assert record.value == 1_500_000
    assert len(record.history) == 2


def test_uncertain_observation_with_candidates() -> None:
    sheet = FactSheet()
    record = sheet.observe(
        "supply_category",
        candidates=["goods", "job_work"],
        source_type=SourceType.SPOKEN,
        original_statement="Party ka maal bhi aata hai",
    )
    assert record.status is FactStatus.UNCERTAIN
    assert record.candidates == ["goods", "job_work"]


def test_declared_unknown_is_uncertain_without_candidates() -> None:
    sheet = FactSheet()
    record = sheet.observe("hsn_code", source_type=SourceType.SPOKEN, declared_unknown=True)
    assert record.status is FactStatus.UNCERTAIN
    assert record.declared_unknown
    assert record.candidates == []


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("annual_turnover", -5),
        ("annual_turnover", "pachees"),
        ("annual_turnover", True),
        ("handmade_percentage", 120),
        ("inter_state_sales", "haan"),
        ("supply_category", "trading"),
        ("state", "   "),
        ("hsn_code", ""),
    ],
)
def test_invalid_values_are_rejected(name: str, value) -> None:
    with pytest.raises(FactValidationError):
        FactSheet().observe(name, value, source_type=SourceType.SPOKEN)


def test_observation_requires_value_candidates_or_declared_unknown() -> None:
    with pytest.raises(FactValidationError):
        FactSheet().observe("annual_turnover", source_type=SourceType.SPOKEN)


def test_unknown_fact_is_rejected() -> None:
    with pytest.raises(ValueError):
        FactSheet().observe("favourite_colour", "blue", source_type=SourceType.SPOKEN)


def test_normalisation() -> None:
    sheet = FactSheet()
    assert sheet.observe("annual_turnover", "25,00,000", source_type=SourceType.TYPED).value == 2_500_000
    assert sheet.observe("hsn_code", "7419 80", source_type=SourceType.TYPED).value == "741980"
    assert sheet.observe("supply_category", " Goods ", source_type=SourceType.TYPED).value == "goods"
    destinations = sheet.observe(
        "inter_state_destinations", ["Rajasthan", "Delhi", "Rajasthan"], source_type=SourceType.SPOKEN
    )
    assert destinations.value == ["Delhi", "Rajasthan"]
