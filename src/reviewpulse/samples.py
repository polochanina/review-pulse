"""Made-up fake reviews for demonstrating the dispute assistant on top of real data.

Their ids start with "sample-", the UI badges them, and `remove_samples()` deletes them again. Tags are
hand-written, so adding them needs no API key.
"""

from __future__ import annotations

from datetime import timedelta

from sqlalchemy import delete, select

from reviewpulse.config import get_settings
from reviewpulse.db import (
    DisputeCase,
    Location,
    ReplyDraft,
    Review,
    ReviewAspect,
    ReviewTagRow,
    session_scope,
)
from reviewpulse.places import load_places

SAMPLE_PREFIX = "sample-"

# (id, hours ago, text, language, overall, aspects, needs_reply, urgency, suspicious reason, English summary)
_SAMPLES = [
    (
        "advert",
        4,
        "Best phone repair in Kraków!!! 50% off this week only, message us at www.example-fixphone.biz",
        "en",
        "neutral",
        {},
        False,
        "low",
        "The review is an advertisement for a phone repair service.",
        "Advertisement for a phone repair service.",
    ),
    (
        "wrong-business",
        9,
        "Fatalny fryzjer, zepsuli mi kolor i kazali zapłacić 300 zł za balayage. Nie idźcie do tego salonu.",
        "pl",
        "negative",
        {},
        True,
        "medium",
        "The review is about a hair salon, not a café.",
        "Complaint about a hair salon.",
    ),
    (
        "copy-a",
        20,
        "Okropne miejsce, wszystko nieświeże, obsługa tragiczna. Omijajcie z daleka, nie warto wydawać tam "
        "ani złotówki!",
        "pl",
        "negative",
        {"food": "negative", "service": "negative"},
        True,
        "medium",
        None,
        "Says everything is stale, service is terrible, and tells people to stay away.",
    ),
    (
        "copy-b",
        22,
        "Okropne miejsce, wszystko nieświeże i obsługa tragiczna. Omijajcie z daleka, nie warto tam wydawać "
        "ani złotówki!!!",
        "pl",
        "negative",
        {"food": "negative", "service": "negative"},
        True,
        "medium",
        None,
        "Says everything is stale, service is terrible, and tells people to stay away.",
    ),
    (
        "ex-employee",
        30,
        "I used to work here until they let me go last month, so trust me: don't give these people your money. "
        "Go to the bakery I work at now instead.",
        "en",
        "negative",
        {},
        True,
        "medium",
        None,
        "A former employee, now at another bakery, tells people not to buy here.",
    ),
]


def add_samples() -> int:
    """Add the sample reviews to the owner's café. Idempotent; returns how many were added."""
    target = load_places().target.key
    now = get_settings().now()
    added = 0
    with session_scope() as s:
        loc = s.scalar(select(Location).where(Location.key == target))
        for i, (slug, hours, text, lang, overall, aspects, needs_reply, urgency, reason, summary) in enumerate(
            _SAMPLES
        ):
            rid = SAMPLE_PREFIX + slug
            if s.get(Review, rid):
                continue
            s.add(
                Review(
                    id=rid,
                    location_id=loc.id,
                    author=f"Sample Reviewer{i + 1}",
                    rating=1,
                    text=text,
                    published_at=now - timedelta(hours=hours),
                    source="sample",
                    tag_status="done",
                )
            )
            raw = {
                "overall_sentiment": overall,
                "urgency": urgency,
                "aspects": [{"aspect": a, "sentiment": v} for a, v in aspects.items()],
            }
            s.add(
                ReviewTagRow(
                    review_id=rid,
                    language=lang,
                    overall_sentiment=overall,
                    summary_en=summary,
                    needs_reply=needs_reply,
                    urgency=urgency,
                    suspicious=reason is not None,
                    suspicious_reason=reason,
                    model="sample",
                    raw=raw,
                )
            )
            for aspect, sentiment in aspects.items():
                s.add(ReviewAspect(review_id=rid, aspect=aspect, sentiment=sentiment, evidence="-"))
            added += 1
    return added


def remove_samples() -> int:
    """Delete every sample review and everything attached to it. Returns how many reviews were removed."""
    like = f"{SAMPLE_PREFIX}%"
    with session_scope() as s:
        for table in (ReviewAspect, ReviewTagRow, ReplyDraft, DisputeCase):
            s.execute(delete(table).where(table.review_id.like(like)))
        return s.execute(delete(Review).where(Review.id.like(like))).rowcount
