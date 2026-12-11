"""Owner corrections to one review: its reply and the labels the tagger gave it.

What Google sent (date, rating, review text) is never changed. Every page reads the same tables, so an
edit shows up everywhere on its next load.
"""

from __future__ import annotations

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from reviewpulse.analytics import reply_state
from reviewpulse.config import get_settings
from reviewpulse.db import DisputeCase, ReplyDraft, Review, ReviewAspect, ReviewTagRow
from reviewpulse.models import ReviewUpdate

OWNER = "owner"  # marks values typed by a person rather than produced by a model


def update_review(s: Session, review_id: str, update: ReviewUpdate) -> None:
    review = s.get(Review, review_id)
    if review is None:
        raise KeyError(f"review {review_id} not found")
    tags = review.tags or _blank_tags(s, review)

    if update.sentiment is not None:
        tags.overall_sentiment = update.sentiment.value
    if update.urgency is not None:
        tags.urgency = update.urgency.value
    if update.topics is not None:
        _set_topics(s, review, {a.value: v.value for a, v in update.topics.items()})
    if update.suspicious is not None:
        _set_suspicious(s, review_id, tags, update.suspicious)
    if update.reply is not None or update.reply_status is not None:
        _set_reply(s, review, tags, update.reply, update.reply_status)

    s.flush()
    s.expire(review, ["aspects"])
    # `raw` is what reply drafting reads, so it has to agree with the columns.
    tags.raw = {
        **tags.raw,
        "overall_sentiment": tags.overall_sentiment,
        "urgency": tags.urgency,
        "needs_reply": tags.needs_reply,
        "suspicious": tags.suspicious,
        "suspicious_reason": tags.suspicious_reason,
        "aspects": [{"aspect": a.aspect, "sentiment": a.sentiment, "evidence": a.evidence} for a in review.aspects],
    }


def _blank_tags(s: Session, review: Review) -> ReviewTagRow:
    """Starting labels for a review the tagger has not reached yet, guessed from the stars."""
    sentiment = "negative" if review.rating <= 2 else "neutral" if review.rating == 3 else "positive"
    row = ReviewTagRow(
        review=review,
        language="und",
        overall_sentiment=sentiment,
        summary_en="",
        needs_reply=review.rating <= 2,
        urgency="low",
        suspicious=False,
        model=OWNER,
        raw={},
    )
    s.add(row)
    review.tag_status = "done"  # otherwise the next tagging run would overwrite the owner's labels
    return row


def _set_topics(s: Session, review: Review, topics: dict[str, str]) -> None:
    evidence = {a.aspect: a.evidence for a in review.aspects}
    s.execute(delete(ReviewAspect).where(ReviewAspect.review_id == review.id))
    for aspect, sentiment in topics.items():
        s.add(
            ReviewAspect(
                review_id=review.id, aspect=aspect, sentiment=sentiment, evidence=evidence.get(aspect, "Set by owner")
            )
        )


def _set_suspicious(s: Session, review_id: str, tags: ReviewTagRow, suspicious: bool) -> None:
    case = s.get(DisputeCase, review_id)
    tags.suspicious = suspicious
    if suspicious:
        tags.suspicious_reason = "Marked by the owner."
        if case and case.status == "dismissed":
            case.status = "assessed"
    else:
        tags.suspicious_reason = None
        # A dismissed case also silences the automatic signals (burst, duplicate text).
        if case is None:
            case = DisputeCase(review_id=review_id)
            s.add(case)
        case.status = "dismissed"


def _set_reply(s: Session, review: Review, tags: ReviewTagRow, reply: str | None, status: str | None) -> None:
    drafts = list(s.scalars(select(ReplyDraft).where(ReplyDraft.review_id == review.id).order_by(ReplyDraft.id)))
    latest = drafts[-1] if drafts else None
    old_status, old_text = reply_state(review, latest, tags.needs_reply)
    text = old_text if reply is None else reply.strip()

    if status is None:  # only the text was edited
        if not text:
            status = "needs reply" if tags.needs_reply else "no reply needed"
        elif old_status in ("replied", "draft", "approved draft"):
            status = old_status
        else:
            status = "draft"

    if status in ("needs reply", "no reply needed"):
        tags.needs_reply = status == "needs reply"
        review.owner_reply = review.owner_reply_at = None
        for d in drafts:
            s.delete(d)
        return

    if not text:
        raise ValueError(f"Write a reply before setting the status to '{status}'.")
    tags.needs_reply = True
    if status == "replied":
        review.owner_reply = text
        review.owner_reply_at = review.owner_reply_at or get_settings().now()
        return

    review.owner_reply = review.owner_reply_at = None
    if latest is None:
        latest = ReplyDraft(review_id=review.id, draft=text, model=OWNER)
        s.add(latest)
    if status == "approved draft":
        latest.status, latest.final_text = "approved", text
    else:
        latest.status, latest.draft, latest.final_text = "draft", text, None
