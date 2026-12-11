"""Review dispute assistant: does a review break Google's content policy, and if so, what do we send?

    LLM assessment -> code guardrails -> saved case -> owner copies the request and reports it by hand

Nothing is submitted to Google. The guardrails exist because the costly mistake is reporting a real customer.
"""

from __future__ import annotations

from langchain_core.messages import HumanMessage, SystemMessage
from sqlalchemy.orm import selectinload

from reviewpulse import analytics, prompts
from reviewpulse.config import get_settings
from reviewpulse.db import DisputeCase, Review, session_scope
from reviewpulse.llm import model_id, structured
from reviewpulse.models import DisputeAssessment, DisputeCategory
from reviewpulse.places import load_places
from reviewpulse.prompt_settings import brand_name
from reviewpulse.tracing import run_config


def _norm(text: str) -> str:
    return " ".join(text.split()).casefold()


def quote_in_text(quote: str, text: str | None) -> bool:
    return bool(quote.strip()) and _norm(quote) in _norm(text or "")


def _reply_instead(reasoning: str) -> DisputeAssessment:
    return DisputeAssessment(category=DisputeCategory.none, verdict="reply", confidence="high", reasoning=reasoning)


def apply_guardrails(a: DisputeAssessment, text: str | None) -> DisputeAssessment:
    """Deterministic corrections on top of the model's answer."""
    if a.verdict == "report" and not (text or "").strip():
        return _reply_instead("There is no text to judge, and timing signals alone are not enough to report a review.")
    if a.verdict == "reply" or a.category == DisputeCategory.none:
        return a.model_copy(
            update={
                "verdict": "reply",
                "category": DisputeCategory.none,
                "evidence_quotes": [],
                "removal_request": None,
            }
        )
    return a.model_copy(update={"evidence_quotes": [q for q in a.evidence_quotes if quote_in_text(q, text)]})


def assess_raw(
    text: str, rating: int, signals: list[str], business: str, model: str | None = None
) -> DisputeAssessment:
    """The model's answer before guardrails (the eval measures this too). No reviewer name is ever sent."""
    name = model_id("smart", model)
    system = prompts.load("dispute").format(business=business, city=load_places().brand.city)
    user = (
        f"Star rating: {rating}/5\n"
        f"Signals: {'; '.join(signals) or 'none'}\n"
        f"Review:\n<review>\n{text or '(no text, rating only)'}\n</review>"
    )
    out = structured(DisputeAssessment, role="smart", model=name).invoke(
        [SystemMessage(system), HumanMessage(user)], config=run_config("assess_dispute", model=name)
    )
    if out.get("parsing_error") or out.get("parsed") is None:
        raise ValueError(f"dispute output failed validation: {out.get('parsing_error')}")
    return out["parsed"]


def assess(
    text: str | None, rating: int, signals: list[str] | None = None, business: str | None = None, model=None
) -> DisputeAssessment:
    """Pure assessment (no DB). A rating without text and without signals needs no LLM call."""
    signals = signals or []
    if not (text or "").strip() and not signals:
        return _reply_instead("A star rating without text does not break any content policy.")
    business = business or brand_name(load_places().target)
    return apply_guardrails(assess_raw(text or "", rating, signals, business, model), text)


def assess_review(review_id: str, model: str | None = None) -> None:
    """Assess one stored review and save the result as its dispute case."""
    with session_scope() as s:
        review = s.get(Review, review_id, options=[selectinload(Review.location)])
        if review is None:
            raise KeyError(f"review {review_id} not found")
        text, rating = review.text, review.rating
        place = load_places().by_key(review.location.key)
        signals = analytics.location_signals(s, review.location).get(review_id, [])
    a = assess(text, rating, signals, brand_name(place), model)
    with session_scope() as s:
        case = s.get(DisputeCase, review_id)
        if case is None:
            case = DisputeCase(review_id=review_id, status="assessed")
            s.add(case)
        elif case.status == "dismissed":
            case.status = "assessed"  # checking again reopens it
        case.verdict, case.category, case.confidence = a.verdict, a.category.value, a.confidence
        case.reasoning, case.evidence, case.signals = a.reasoning, a.evidence_quotes, signals
        case.request_text, case.model = a.removal_request, model_id("smart", model)


def set_status(review_id: str, status: str, request_text: str | None = None) -> None:
    """Record what the owner did: reported it to Google, or decided it is not fake."""
    with session_scope() as s:
        if s.get(Review, review_id) is None:
            raise KeyError(f"review {review_id} not found")
        case = s.get(DisputeCase, review_id)
        if case is None:
            case = DisputeCase(review_id=review_id)
            s.add(case)
        case.status = status
        if request_text is not None:
            case.request_text = request_text
        if status == "reported":
            case.reported_at = get_settings().now()
