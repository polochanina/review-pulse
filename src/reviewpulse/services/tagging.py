"""LLM review tagging: `tag_review` turns one review into validated ReviewTags; `tag_pending` tags every
untagged review in the database and writes the result to `review_tags` and `review_aspects`."""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass

from langchain_core.messages import HumanMessage, SystemMessage
from sqlalchemy import delete, select

from reviewpulse import prompts
from reviewpulse.db import Location, Review, ReviewAspect, ReviewTagRow, session_scope
from reviewpulse.llm import model_id, structured
from reviewpulse.models import ReviewTags, Sentiment, Urgency
from reviewpulse.tracing import run_config

log = logging.getLogger(__name__)


@dataclass
class TagResult:
    tags: ReviewTags
    model: str
    input_tokens: int
    output_tokens: int
    latency_s: float


def _rating_only(rating: int) -> ReviewTags:
    """Star-only reviews need no LLM call: deterministic, free, and exactly what the prompt would say."""
    sentiment = Sentiment.negative if rating <= 2 else Sentiment.neutral if rating == 3 else Sentiment.positive
    return ReviewTags(
        language="und",
        overall_sentiment=sentiment,
        aspects=[],
        summary_en=f"{rating}-star rating without text.",
        needs_reply=rating <= 2,
        urgency=Urgency.medium if rating <= 2 else Urgency.low,
        suspicious=False,
    )


def tag_review(text: str | None, rating: int, model: str | None = None, review_id: str | None = None) -> TagResult:
    name = model_id("fast", model)
    if not (text or "").strip():
        return TagResult(_rating_only(rating), "rule:rating-only", 0, 0, 0.0)

    chain = structured(ReviewTags, role="fast", model=name)
    messages = [
        SystemMessage(prompts.load("tagging")),
        HumanMessage(f"Star rating: {rating}/5\nReview:\n<review>\n{text}\n</review>"),
    ]
    t0 = time.perf_counter()
    out = chain.invoke(messages, config=run_config("tag_review", review_id=review_id, model=name))
    latency = time.perf_counter() - t0
    if out.get("parsing_error") or out.get("parsed") is None:
        raise ValueError(f"tagging output failed validation: {out.get('parsing_error')}")
    usage = getattr(out["raw"], "usage_metadata", None) or {}
    return TagResult(out["parsed"], name, usage.get("input_tokens", 0), usage.get("output_tokens", 0), latency)


def _save_tags(s, review: Review, result: TagResult) -> None:
    """Replace any existing tags of `review` with `result`, keeping the first mention per aspect."""
    t = result.tags
    s.execute(delete(ReviewAspect).where(ReviewAspect.review_id == review.id))
    existing = s.get(ReviewTagRow, review.id)
    if existing:
        s.delete(existing)
        s.flush()
    s.add(
        ReviewTagRow(
            review_id=review.id,
            language=t.language,
            overall_sentiment=t.overall_sentiment.value,
            summary_en=t.summary_en,
            needs_reply=t.needs_reply,
            urgency=t.urgency.value,
            suspicious=t.suspicious,
            suspicious_reason=t.suspicious_reason,
            model=result.model,
            raw=t.model_dump(mode="json"),
        )
    )
    seen = set()
    for a in t.aspects:
        if a.aspect in seen:
            continue
        seen.add(a.aspect)
        s.add(
            ReviewAspect(review_id=review.id, aspect=a.aspect.value, sentiment=a.sentiment.value, evidence=a.evidence)
        )
    review.tag_status = "done"


def tag_pending(location_key: str | None = None, model: str | None = None) -> int:
    """Tag every pending review (one transaction per review). Returns how many were tagged."""
    with session_scope() as s:
        q = select(Review.id).join(Location).where(Review.tag_status != "done")
        if location_key:
            q = q.where(Location.key == location_key)
        ids = list(s.scalars(q))
    for rid in ids:
        with session_scope() as s:
            review = s.get(Review, rid)
            result = tag_review(review.text, review.rating, model=model, review_id=rid)
            _save_tags(s, review, result)
            log.info(
                "tagged %s sentiment=%s tokens=%s/%s %.2fs",
                rid[:12],
                result.tags.overall_sentiment.value,
                result.input_tokens,
                result.output_tokens,
                result.latency_s,
            )
    return len(ids)
