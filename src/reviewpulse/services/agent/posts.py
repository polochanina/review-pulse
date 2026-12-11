"""Social post drafts built from guest praise, as a fixed workflow (same shape as the report):

    pick genuine positive reviews -> write (LLM) -> check every claim cites a real quote --fail--> write again
                                                                                      \\--pass/max--> save draft

Posts are drafts: the owner edits, schedules and approves. Nothing is published.
"""

from __future__ import annotations

import json
import re
from datetime import date

from langchain_core.messages import HumanMessage, SystemMessage
from sqlalchemy import select

from reviewpulse import analytics, prompts
from reviewpulse.db import Location, SocialPost, session_scope
from reviewpulse.llm import model_id, structured
from reviewpulse.models import PostDraft
from reviewpulse.places import load_places
from reviewpulse.prompt_settings import brand_name, default_instructions, get_instructions
from reviewpulse.services.agent.disputes import quote_in_text
from reviewpulse.services.agent.report import find_unsupported_numbers
from reviewpulse.tracing import run_config

MAX_ATTEMPTS = 2
PLATFORMS = {
    "google": "Google Business Profile update. Plain and informative, under 600 characters, no hashtags.",
    "facebook": "Facebook post. Conversational, under 500 characters.",
}


def check_post(draft: PostDraft, reviews: list[dict]) -> list[str]:
    """Problems that make a post untraceable: no cited claims, invented quotes or numbers."""
    texts = {r["review_id"]: r["text"] for r in reviews}
    issues = []
    if not draft.claims:
        issues.append("The post cites no claims.")
    for c in draft.claims:
        if c.review_id not in texts:
            issues.append(f"'{c.claim}' cites a review that was not supplied.")
        elif not quote_in_text(c.quote, texts[c.review_id]):
            issues.append(f"'{c.claim}' quotes text that is not in the review.")
    numbers = [float(n.replace(",", ".")) for t in texts.values() for n in re.findall(r"\d+(?:[.,]\d+)?", t)]
    if unsupported := find_unsupported_numbers(draft.text, {"numbers": numbers}):
        issues.append(f"Numbers that no review mentions: {', '.join(unsupported)}.")
    return issues


def write_post(
    reviews: list[dict], location_key: str, platform: str, style: str, model: str | None = None, feedback=None
) -> PostDraft:
    place = load_places().by_key(location_key)
    name = model_id("smart", model)
    system = prompts.load("post").format(
        brand=brand_name(place),
        city=load_places().brand.city,
        platform_guidance=PLATFORMS[platform],
        style=style.strip(),
    )
    material = [{"review_id": r["review_id"], "rating": r["rating"], "text": r["text"]} for r in reviews]
    user = "REVIEWS:\n" + json.dumps(material, ensure_ascii=False, indent=1)
    if feedback:
        issues, previous = feedback
        user += f"\n\nYour previous draft failed these checks: {issues}\nFix them.\nPrevious draft:\n{previous}"
    out = structured(PostDraft, role="smart", model=name).invoke(
        [SystemMessage(system), HumanMessage(user)], config=run_config("write_post", location=location_key)
    )
    if out.get("parsing_error") or out.get("parsed") is None:
        raise ValueError(f"post output failed validation: {out.get('parsing_error')}")
    return out["parsed"]


def generate_post(
    reviews: list[dict], location_key: str, platform: str, style: str | None = None, model: str | None = None
) -> tuple[PostDraft, list[str]]:
    """Write, check, and rewrite once if needed. No DB, so evals can call it directly."""
    style = style or default_instructions(location_key, "post")
    draft, issues, feedback = None, [], None
    for _ in range(MAX_ATTEMPTS):
        draft = write_post(reviews, location_key, platform, style, model, feedback)
        issues = check_post(draft, reviews)
        if not issues:
            break
        feedback = (issues, draft.text)
    return draft, issues


def _view(post: SocialPost) -> dict:
    return {
        "id": post.id,
        "platform": post.platform,
        "text": post.text,
        "claims": post.claims,
        "check_passed": post.check_passed,
        "issues": post.issues,
        "status": post.status,
        "scheduled_for": post.scheduled_for.isoformat() if post.scheduled_for else None,
        "created_at": post.created_at.isoformat(),
    }


def create_post(location_key: str, platform: str, model: str | None = None) -> dict:
    with session_scope() as s:
        reviews = analytics.praise_reviews(s, location_key)
        style, _ = get_instructions(s, location_key, "post")
        loc_id = s.scalar(select(Location.id).where(Location.key == location_key))
    if not reviews:
        raise analytics.ToolInputError("No recent positive reviews with text to write a post from.")
    draft, issues = generate_post(reviews, location_key, platform, style, model)
    dates = {r["review_id"]: r["date"] for r in reviews}
    with session_scope() as s:
        row = SocialPost(
            location_id=loc_id,
            platform=platform,
            text=draft.text,
            claims=[{**c.model_dump(), "date": dates.get(c.review_id)} for c in draft.claims],
            check_passed=not issues,
            issues=issues,
            model=model_id("smart", model),
        )
        s.add(row)
        s.flush()
        return _view(row)


def list_posts(location_key: str) -> list[dict]:
    with session_scope() as s:
        q = select(SocialPost).join(Location, SocialPost.location_id == Location.id)
        q = q.where(Location.key == location_key).order_by(SocialPost.id.desc()).limit(30)
        return [_view(p) for p in s.scalars(q)]


def approve_post(post_id: int, text: str, scheduled_for: date | None = None) -> dict:
    with session_scope() as s:
        row = s.get(SocialPost, post_id)
        if row is None:
            raise KeyError(f"post {post_id} not found")
        row.status, row.text, row.scheduled_for = "approved", text, scheduled_for
        return _view(row)
