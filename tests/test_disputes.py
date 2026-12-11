import pytest
from sqlalchemy import delete

from reviewpulse import analytics
from reviewpulse.db import DisputeCase, session_scope
from reviewpulse.models import DisputeAssessment
from reviewpulse.services.agent import disputes

LAJKONIK = "lajkonik-zablocie"
SPAM = "syn-L14"  # the crypto advert in the fixtures; tagged needs_reply=False


def assessment(verdict="report", category="advertising", quotes=("crypto tips",)):
    return DisputeAssessment(
        category=category,
        verdict=verdict,
        confidence="high",
        reasoning="r",
        evidence_quotes=list(quotes),
        removal_request="Please remove it.",
    )


@pytest.fixture
def clean_cases(seeded_db):
    yield
    with session_scope() as s:
        s.execute(delete(DisputeCase))


def test_guardrails_drop_invented_quotes():
    a = disputes.apply_guardrails(assessment(quotes=["crypto   TIPS", "never said this"]), "My crypto tips!!!")
    assert a.verdict == "report" and a.evidence_quotes == ["crypto   TIPS"]


@pytest.mark.parametrize(
    "raw",
    [assessment(verdict="report", category="none"), assessment(verdict="reply", category="advertising")],
)
def test_guardrails_turn_inconsistent_answers_into_reply(raw):
    a = disputes.apply_guardrails(raw, "My crypto tips")
    assert (a.verdict, a.category, a.removal_request, a.evidence_quotes) == ("reply", "none", None, [])


def test_signals_alone_never_lead_to_a_report():
    assert disputes.apply_guardrails(assessment(), "").verdict == "reply"


def test_rating_only_review_needs_no_llm(monkeypatch):
    monkeypatch.setattr(disputes, "assess_raw", lambda *a, **k: pytest.fail("LLM called"))
    assert disputes.assess(None, 1).verdict == "reply"


def test_spam_is_first_in_the_inbox_even_without_needing_a_reply(clean_cases):
    with session_scope() as s:
        inbox = analytics.inbox(s, LAJKONIK)
    assert inbox[0]["review_id"] == SPAM and inbox[0]["is_suspect"]
    assert not any(x["is_suspect"] for x in inbox[1:])
    assert inbox[1]["urgency"] == "high"  # then by urgency


def test_assess_then_report_closes_the_suspect(clean_cases, monkeypatch):
    monkeypatch.setattr(disputes, "assess_raw", lambda *a, **k: assessment())
    disputes.assess_review(SPAM)
    with session_scope() as s:
        item = analytics.suspects(s, LAJKONIK)[0]
    assert item["is_open"] and item["case"]["verdict"] == "report"

    disputes.set_status(SPAM, "reported", "Edited request")
    with session_scope() as s:
        item = analytics.suspects(s, LAJKONIK)[0]
        brief = analytics.location_brief(s, LAJKONIK, days=30)
    assert not item["is_open"] and item["case"]["request_text"] == "Edited request"
    assert brief["open_suspects"] == 0


def test_dismissed_review_leaves_the_inbox(clean_cases):
    disputes.set_status(SPAM, "dismissed")
    with session_scope() as s:
        assert SPAM not in {x["review_id"] for x in analytics.inbox(s, LAJKONIK)}


def test_any_review_can_be_opened_for_reporting(clean_cases):
    with session_scope() as s:
        items = analytics.suspects(s, LAJKONIK, include="syn-L02")
    assert items[0]["review_id"] == "syn-L02" and not items[0]["flagged"]
