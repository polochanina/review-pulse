"""SQLAlchemy schema + session helpers. SQLite file for the local POC and tests."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import date, datetime
from functools import lru_cache

from sqlalchemy import (
    JSON,
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    create_engine,
    select,
)
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, relationship

from reviewpulse.config import get_settings


def _now() -> datetime:
    return get_settings().now()


class Base(DeclarativeBase):
    pass


class Location(Base):
    __tablename__ = "locations"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    key: Mapped[str] = mapped_column(String(80), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(200))
    google_id: Mapped[str] = mapped_column(String(80))
    is_target: Mapped[bool] = mapped_column(Boolean, default=False)


class Review(Base):
    __tablename__ = "reviews"
    id: Mapped[str] = mapped_column(String(200), primary_key=True)  # source review id
    location_id: Mapped[int] = mapped_column(ForeignKey("locations.id"), index=True)
    author: Mapped[str | None] = mapped_column(String(200))
    rating: Mapped[int] = mapped_column(Integer)
    text: Mapped[str | None] = mapped_column(Text)
    published_at: Mapped[datetime] = mapped_column(DateTime, index=True)
    owner_reply: Mapped[str | None] = mapped_column(Text)
    owner_reply_at: Mapped[datetime | None] = mapped_column(DateTime)
    source: Mapped[str] = mapped_column(String(40), default="google")
    ingested_at: Mapped[datetime] = mapped_column(DateTime, default=_now)
    tag_status: Mapped[str] = mapped_column(String(20), default="pending", index=True)  # pending|done

    location: Mapped[Location] = relationship()
    tags: Mapped[ReviewTagRow | None] = relationship(back_populates="review", uselist=False)
    aspects: Mapped[list[ReviewAspect]] = relationship(back_populates="review")


class ReviewTagRow(Base):
    __tablename__ = "review_tags"
    review_id: Mapped[str] = mapped_column(ForeignKey("reviews.id"), primary_key=True)
    language: Mapped[str] = mapped_column(String(10))
    overall_sentiment: Mapped[str] = mapped_column(String(10), index=True)
    summary_en: Mapped[str] = mapped_column(Text)
    needs_reply: Mapped[bool] = mapped_column(Boolean, index=True)
    urgency: Mapped[str] = mapped_column(String(10))
    suspicious: Mapped[bool] = mapped_column(Boolean, default=False)
    suspicious_reason: Mapped[str | None] = mapped_column(Text)
    model: Mapped[str] = mapped_column(String(80))
    raw: Mapped[dict] = mapped_column(JSON)
    tagged_at: Mapped[datetime] = mapped_column(DateTime, default=_now)

    review: Mapped[Review] = relationship(back_populates="tags")


class ReviewAspect(Base):
    """Normalised aspect mentions: one row per (review, aspect). Makes aspect queries plain SQL."""

    __tablename__ = "review_aspects"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    review_id: Mapped[str] = mapped_column(ForeignKey("reviews.id"), index=True)
    aspect: Mapped[str] = mapped_column(String(20), index=True)
    sentiment: Mapped[str] = mapped_column(String(10))
    evidence: Mapped[str] = mapped_column(Text)

    review: Mapped[Review] = relationship(back_populates="aspects")


class ReplyDraft(Base):
    __tablename__ = "reply_drafts"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    review_id: Mapped[str] = mapped_column(ForeignKey("reviews.id"), index=True)
    draft: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20), default="draft")  # draft|approved
    final_text: Mapped[str | None] = mapped_column(Text)
    model: Mapped[str] = mapped_column(String(80))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)


class Report(Base):
    __tablename__ = "reports"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    location_id: Mapped[int] = mapped_column(ForeignKey("locations.id"), index=True)
    period_start: Mapped[datetime] = mapped_column(DateTime)
    period_end: Mapped[datetime] = mapped_column(DateTime)
    content_md: Mapped[str] = mapped_column(Text)
    stats: Mapped[dict] = mapped_column(JSON)
    check_passed: Mapped[bool] = mapped_column(Boolean)
    unsupported_numbers: Mapped[list] = mapped_column(JSON, default=list)
    model: Mapped[str] = mapped_column(String(80))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)

    location: Mapped[Location] = relationship()


class PromptSetting(Base):
    """An owner-edited prompt that replaces the default for one location."""

    __tablename__ = "prompt_settings"
    location_id: Mapped[int] = mapped_column(ForeignKey("locations.id"), primary_key=True)
    kind: Mapped[str] = mapped_column(String(20), primary_key=True)  # reply|post
    text: Mapped[str] = mapped_column(Text)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=_now, onupdate=_now)


class DisputeCase(Base):
    """The policy assessment of one review and what the owner did about it."""

    __tablename__ = "dispute_cases"
    review_id: Mapped[str] = mapped_column(ForeignKey("reviews.id"), primary_key=True)
    status: Mapped[str] = mapped_column(String(20), default="assessed")  # assessed|reported|dismissed
    verdict: Mapped[str | None] = mapped_column(String(10))  # report|reply (None if dismissed unassessed)
    category: Mapped[str | None] = mapped_column(String(30))
    confidence: Mapped[str | None] = mapped_column(String(10))
    reasoning: Mapped[str | None] = mapped_column(Text)
    evidence: Mapped[list] = mapped_column(JSON, default=list)
    signals: Mapped[list] = mapped_column(JSON, default=list)
    request_text: Mapped[str | None] = mapped_column(Text)
    model: Mapped[str | None] = mapped_column(String(80))
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=_now, onupdate=_now)
    reported_at: Mapped[datetime | None] = mapped_column(DateTime)


class GeneratedReview(Base):
    """A made-up review for the dispute demo. Kept out of `reviews` so nothing else in the app can read it."""

    __tablename__ = "generated_reviews"
    id: Mapped[str] = mapped_column(String(200), primary_key=True)  # gen-<café>-<slug>
    location_id: Mapped[int] = mapped_column(ForeignKey("locations.id"), index=True)
    rating: Mapped[int] = mapped_column(Integer)
    text: Mapped[str] = mapped_column(Text)
    published_at: Mapped[datetime] = mapped_column(DateTime)
    is_generated: Mapped[bool] = mapped_column(Boolean)
    is_fake: Mapped[bool] = mapped_column(Boolean)
    fake_reason: Mapped[str] = mapped_column(Text)


class GeneratedReviewCase(Base):
    """What the owner clicked on a generated review. Recorded only: nothing is sent anywhere."""

    __tablename__ = "generated_review_cases"
    review_id: Mapped[str] = mapped_column(ForeignKey("generated_reviews.id"), primary_key=True)
    status: Mapped[str] = mapped_column(String(20))  # reported|dismissed
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=_now, onupdate=_now)


class SocialPost(Base):
    __tablename__ = "social_posts"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    location_id: Mapped[int] = mapped_column(ForeignKey("locations.id"), index=True)
    platform: Mapped[str] = mapped_column(String(20), default="any")  # unused, kept for existing DBs
    text: Mapped[str] = mapped_column(Text)
    claims: Mapped[list] = mapped_column(JSON, default=list)
    check_passed: Mapped[bool] = mapped_column(Boolean)
    issues: Mapped[list] = mapped_column(JSON, default=list)
    status: Mapped[str] = mapped_column(String(20), default="draft")  # draft|approved
    scheduled_for: Mapped[date | None] = mapped_column(Date)
    model: Mapped[str] = mapped_column(String(80))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)


# ---------- engine / sessions


@lru_cache
def get_engine() -> Engine:
    return create_engine(get_settings().database_url)


@contextmanager
def session_scope() -> Iterator[Session]:
    session = Session(get_engine(), expire_on_commit=False)
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def init_db() -> None:
    """Create tables and upsert the hardcoded locations. Idempotent; called on API startup."""
    from reviewpulse.places import load_places

    Base.metadata.create_all(get_engine())
    with session_scope() as s:
        for place in load_places().locations:
            loc = s.scalar(select(Location).where(Location.key == place.key))
            if loc is None:
                loc = Location(key=place.key)
                s.add(loc)
            loc.name, loc.google_id, loc.is_target = place.name, place.google_id, place.is_target
