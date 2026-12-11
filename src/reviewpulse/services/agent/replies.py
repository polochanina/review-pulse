"""Brand-voice reply drafting (human-in-the-loop: drafts are saved, an owner approves; nothing is posted)."""

from __future__ import annotations

from langchain_core.messages import HumanMessage, SystemMessage
from sqlalchemy.orm import selectinload

from reviewpulse import prompts
from reviewpulse.db import ReplyDraft, Review, session_scope
from reviewpulse.llm import chat_model, model_id, text_of
from reviewpulse.places import load_places
from reviewpulse.prompt_settings import brand_name, default_instructions, get_instructions
from reviewpulse.tracing import run_config


def reply_system_prompt(location_key: str | None = None, instructions: str | None = None) -> str:
    """System prompt for one café (default: the owner's). `instructions` replaces the default voice."""
    places = load_places()
    place = places.by_key(location_key) if location_key else places.target
    b = places.brand
    offers = b.allowed_offers if place.is_target else []
    return prompts.load("reply").format(
        brand=brand_name(place),
        city=b.city,
        voice=(instructions or default_instructions(place.key, "reply")).strip(),
        contact_email=b.contact_email,
        allowed_offers=", ".join(offers) or "none",
    )


def first_name(author: str | None) -> str | None:
    return author.split()[0] if author and author.strip() else None


def generate_reply(
    text: str | None,
    rating: int,
    author: str | None = None,
    tags: dict | None = None,
    model: str | None = None,
    location_key: str | None = None,
    instructions: str | None = None,
) -> str:
    """Pure generation (no DB) so evals can call it directly."""
    parts = [f"Star rating: {rating}/5", f"Reviewer first name: {first_name(author) or 'unknown'}"]
    if tags:
        parts.append(
            f"Analysis: sentiment={tags.get('overall_sentiment')}, urgency={tags.get('urgency')}, "
            f"aspects={[(a['aspect'], a['sentiment']) for a in tags.get('aspects', [])]}"
        )
    parts.append(f"Review:\n<review>\n{text or '(no text, rating only)'}\n</review>")
    llm = chat_model("fast", model, max_tokens=1024)
    msg = llm.invoke(
        [SystemMessage(reply_system_prompt(location_key, instructions)), HumanMessage("\n".join(parts))],
        config=run_config("draft_reply", model=model_id("fast", model)),
    )
    return text_of(msg)


def draft_reply(review_id: str, model: str | None = None) -> ReplyDraft:
    with session_scope() as s:
        review = s.get(Review, review_id, options=[selectinload(Review.tags), selectinload(Review.location)])
        if review is None:
            raise KeyError(f"review {review_id} not found")
        text, rating, author = review.text, review.rating, review.author
        tags = review.tags.raw if review.tags else None
        location_key = review.location.key
        instructions, _ = get_instructions(s, location_key, "reply")
    draft = generate_reply(text, rating, author, tags, model, location_key, instructions)
    with session_scope() as s:
        row = ReplyDraft(review_id=review_id, draft=draft, model=model_id("fast", model))
        s.add(row)
        s.flush()
        return row


def approve(draft_id: int, final_text: str) -> ReplyDraft:
    with session_scope() as s:
        row = s.get(ReplyDraft, draft_id)
        if row is None:
            raise KeyError(f"draft {draft_id} not found")
        row.status, row.final_text = "approved", final_text
        # Next step in prod: publish via Google Business Profile API from an outbox worker.
        return row
