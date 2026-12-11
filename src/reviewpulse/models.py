"""Pydantic contracts shared by all services (API payloads, LLM structured outputs)."""

from __future__ import annotations

from datetime import date, datetime
from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, Field


class Aspect(StrEnum):
    coffee = "coffee"
    food = "food"  # bakery, pastries, breakfast, lunch
    service = "service"  # staff friendliness / competence
    wait_time = "wait_time"
    price = "price"
    ambience = "ambience"  # interior, noise, seating, music
    cleanliness = "cleanliness"


class Sentiment(StrEnum):
    positive = "positive"
    negative = "negative"
    neutral = "neutral"
    mixed = "mixed"


class Urgency(StrEnum):
    low = "low"
    medium = "medium"
    high = "high"  # health/safety, discrimination, legal threat, viral-risk complaint


# ---------- ingestion


class ReviewIn(BaseModel):
    """A normalised review, independent of the source (Outscraper, file fixture, ...)."""

    review_id: str
    location_key: str
    author: str | None = None
    rating: int = Field(ge=1, le=5)
    text: str | None = None
    published_at: datetime
    owner_reply: str | None = None
    owner_reply_at: datetime | None = None
    source: str = "google"


# ---------- LLM structured output for tagging


class AspectMention(BaseModel):
    aspect: Aspect
    sentiment: Sentiment
    evidence: str = Field(description="Short quote or paraphrase from the review supporting this label")


class ReviewTags(BaseModel):
    """What the tagging LLM must return for each review."""

    language: str = Field(description="ISO 639-1 code of the review language, e.g. 'pl' or 'en'")
    overall_sentiment: Sentiment
    aspects: list[AspectMention] = Field(
        default_factory=list, description="Only aspects actually mentioned in the review; empty if none"
    )
    summary_en: str = Field(description="One-sentence English summary of the review")
    needs_reply: bool = Field(
        description="True if the business should reply: any complaint, question, or detailed feedback"
    )
    urgency: Urgency
    suspicious: bool = Field(
        description="True if the review looks fake/spam/off-topic (e.g. about a different business, ad, gibberish)"
    )
    suspicious_reason: str | None = None


# ---------- LLM structured output for review disputes


class DisputeCategory(StrEnum):
    """The parts of Google's review content policy we check against."""

    fake_engagement = "fake_engagement"
    off_topic = "off_topic"
    advertising = "advertising"
    conflict_of_interest = "conflict_of_interest"
    harassment = "harassment"
    hate_speech = "hate_speech"
    personal_information = "personal_information"
    profanity = "profanity"
    none = "none"


class DisputeAssessment(BaseModel):
    """What the dispute assistant must return for one review."""

    category: DisputeCategory
    verdict: Literal["report", "reply"]
    confidence: Literal["low", "medium", "high"]
    reasoning: str = Field(description="1-3 sentences in English explaining the verdict to the owner")
    evidence_quotes: list[str] = Field(
        default_factory=list, description="Exact substrings of the review that show the violation"
    )
    removal_request: str | None = Field(default=None, description="Text to send to Google; only when verdict=report")


# ---------- LLM structured output for social posts


class PostClaim(BaseModel):
    claim: str = Field(description="A factual statement made in the post")
    review_id: str = Field(description="The review that supports it")
    quote: str = Field(description="Exact substring of that review")


class PostDraft(BaseModel):
    text: str = Field(description="The post, ready to publish")
    claims: list[PostClaim]


# ---------- API payloads


class ChatRequest(BaseModel):
    message: str
    thread_id: str = "default"
    location_key: str | None = None  # the location the owner is viewing in the UI


class ToolCallTrace(BaseModel):
    name: str
    args: dict


class ChatResponse(BaseModel):
    answer: str
    thread_id: str
    tool_calls: list[ToolCallTrace] = []


class ReportRequest(BaseModel):
    location_key: str
    days: int = 30


class ReportOut(BaseModel):
    id: int
    location_key: str
    period_start: datetime
    period_end: datetime
    content_md: str
    check_passed: bool
    unsupported_numbers: list[str] = []
    created_at: datetime


class ReplyDraftOut(BaseModel):
    id: int
    review_id: str
    draft: str
    status: str
    final_text: str | None = None


class ApproveReplyRequest(BaseModel):
    final_text: str


ReplyStatus = Literal["needs reply", "no reply needed", "draft", "approved draft", "replied"]


class ReviewUpdate(BaseModel):
    """Owner edits to one review; fields left out stay as they are."""

    sentiment: Sentiment | None = None
    urgency: Urgency | None = None
    topics: dict[Aspect, Sentiment] | None = None
    suspicious: bool | None = None
    reply: str | None = Field(default=None, max_length=4000)  # "" removes the reply
    reply_status: ReplyStatus | None = None


class PromptUpdate(BaseModel):
    instructions: str = Field(min_length=1, max_length=4000)


class DisputeStatusRequest(BaseModel):
    status: Literal["reported", "dismissed"]
    request_text: str | None = None


class PostRequest(BaseModel):
    location_key: str
    platform: Literal["google", "facebook"] = "google"


class ApprovePostRequest(BaseModel):
    text: str
    scheduled_for: date | None = None
