from __future__ import annotations

from dataclasses import replace

import pytest

from app.accounts.errors import AccountError
from app.policy import SCENARIOS, apply_scenario
from tests.account_fixtures import World, build_store


@pytest.fixture(params=["memory", "sql"])
def world(request, rulebook, tmp_path) -> World:
    return World(rulebook, build_store(request.param, tmp_path))


def test_register_and_login(world: World) -> None:
    result = world.accounts.register("+91 98765 43210", "4827", "  Noor   Mohammad ", "hi-Latn", True)
    assert result.user.phone == "+919876543210"
    assert result.user.name == "Noor Mohammad"
    assert result.user.consent_version
    assert world.accounts.authenticate(result.token).id == result.user.id
    login = world.accounts.login("9876543210", "4827")
    assert world.accounts.authenticate(login.token).id == result.user.id


@pytest.mark.parametrize(
    ("phone", "pin", "consent", "code"),
    [
        ("9876543210", "4827", False, "consent_required"),
        ("123", "4827", True, "invalid_phone"),
        ("9876543210", "1111", True, "weak_pin"),
    ],
)
def test_registration_rules(world: World, phone: str, pin: str, consent: bool, code: str) -> None:
    with pytest.raises(AccountError) as error:
        world.accounts.register(phone, pin, "Noor", "hi", consent)
    assert error.value.code == code


def test_duplicate_phone_is_rejected(world: World) -> None:
    world.user()
    with pytest.raises(AccountError) as error:
        world.accounts.register("9876543210", "5938", "Other", "en", True)
    assert error.value.code == "phone_taken"


def test_wrong_pins_lock_the_account(world: World) -> None:
    world.user()
    for _ in range(4):
        with pytest.raises(AccountError) as error:
            world.accounts.login("9876543210", "0000")
        assert error.value.code == "bad_credentials"
    with pytest.raises(AccountError) as locked:
        world.accounts.login("9876543210", "0000")
    assert locked.value.code == "account_locked"
    with pytest.raises(AccountError) as still_locked:
        world.accounts.login("9876543210", "4827")
    assert still_locked.value.code == "account_locked"
    world.clock.advance(minutes=16)
    assert world.accounts.login("9876543210", "4827").user.failed_attempts == 0


def test_unknown_phone_and_expired_token(world: World) -> None:
    with pytest.raises(AccountError):
        world.accounts.login("9123456780", "4827")
    token = world.accounts.register("9876543210", "4827", "Noor", "hi", True).token
    world.clock.advance(hours=25)
    with pytest.raises(AccountError) as error:
        world.accounts.authenticate(token)
    assert error.value.code == "token_expired"


def test_save_list_resume_and_delete_assessment(world: World) -> None:
    user = world.user()
    session_id = world.conversation()
    saved = world.accounts.save_assessment(user, session_id, None)
    assert saved.pathway == "HANDICRAFT_EXEMPTION"
    assert saved.title == "peetal artware · Moradabad"
    again = world.accounts.save_assessment(user, session_id, "My brass work")
    assert again.id == saved.id
    assert [a.title for a in world.accounts.assessments(user)] == ["My brass work"]
    view = world.accounts.resume(user, saved.id)
    assert view.id != session_id
    assert view.decision.pathway.value == "HANDICRAFT_EXEMPTION"
    assert world.accounts.save_assessment(user, view.id, None).id == saved.id
    assert len(world.accounts.assessments(user)) == 1
    world.accounts.delete_assessment(user, saved.id)
    assert world.accounts.assessments(user) == []


def test_assessments_are_private(world: World) -> None:
    owner = world.user()
    other = world.user("9123456780", "5938")
    saved = world.accounts.save_assessment(owner, world.conversation(), None)
    with pytest.raises(AccountError) as error:
        world.accounts.assessment(other, saved.id)
    assert error.value.code == "assessment_not_found"
    with pytest.raises(AccountError):
        world.accounts.delete_assessment(other, saved.id)


def test_saving_an_expired_conversation_fails(world: World) -> None:
    user = world.user()
    with pytest.raises(AccountError) as error:
        world.accounts.save_assessment(user, "missing-session", None)
    assert error.value.code == "session_not_found"


def test_demo_policy_change_notifies_only_affected_assessments(world: World) -> None:
    user = world.user()
    affected = world.accounts.save_assessment(user, world.conversation(), "Handmade brass")
    world.accounts.save_assessment(
        user,
        world.conversation(
            "Moradabad mein machine se peetal ke diye, Jaipur bhejta, turnover 25 lakh, online nahi", None
        ),
        "Machine",
    )
    run = world.policy.simulate(user, SCENARIOS["handicraft_limit_10_lakh"], world.rulebook)
    assert (run.assessments_checked, run.notifications_created) == (2, 1)
    [alert] = world.accounts.notifications(user)
    assert alert.demo is True
    assert alert.assessment_id == affected.id
    assert alert.payload["before"]["pathway"] == "HANDICRAFT_EXEMPTION"
    assert alert.payload["after"]["pathway"] == "REGULAR_REGISTRATION"
    assert alert.payload["effective_date"] == "2027-04-01"
    assert alert.payload["assessment_title"] == "Handmade brass"
    assert world.accounts.assessment(user, affected.id).pathway == "HANDICRAFT_EXEMPTION"
    assert world.accounts.mark_read(user, None) == 1
    assert world.accounts.notifications(user)[0].read_at is not None


def test_rulebook_update_reevaluates_saved_assessments(world: World) -> None:
    baseline = world.policy.check_rulebook(world.rulebook)
    assert baseline.ruleset_before is None
    assert world.policy.check_rulebook(world.rulebook).id == baseline.id
    user = world.user()
    saved = world.accounts.save_assessment(user, world.conversation(), None)
    changed = apply_scenario(world.rulebook, replace(SCENARIOS["handicraft_limit_10_lakh"]))
    world.clock.advance(minutes=1)
    run = world.policy.check_rulebook(changed)
    assert run.ruleset_before == world.rulebook.version
    assert (run.assessments_checked, run.notifications_created) == (1, 1)
    [alert] = world.accounts.notifications(user)
    assert alert.demo is False
    assert alert.payload["after"]["pathway"] == "REGULAR_REGISTRATION"
    refreshed = world.accounts.assessment(user, saved.id)
    assert refreshed.pathway == "REGULAR_REGISTRATION"
    assert refreshed.ruleset_version == changed.version


def test_export_and_delete_account(world: World) -> None:
    user = world.user()
    world.accounts.save_assessment(user, world.conversation(), None)
    exported = world.accounts.export(user)
    assert exported["account"]["phone"] == "+91 98XXXXXX10"
    assert len(exported["assessments"]) == 1
    world.accounts.delete_account(user)
    assert world.store.user_by_id(user.id) is None
    assert world.store.assessments_for(user.id) == []
    with pytest.raises(AccountError):
        world.accounts.login("9876543210", "4827")
