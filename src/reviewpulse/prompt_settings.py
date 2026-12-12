"""Per-café editable prompts for replies and social posts.

Only the voice/style part is editable. The hard rules stay in prompts/reply.md and prompts/post.md, so an
owner can change how the café sounds but not switch off the safety rules.
"""

from __future__ import annotations

from typing import Literal

from sqlalchemy import select
from sqlalchemy.orm import Session

from reviewpulse import prompts
from reviewpulse.db import Location, PromptSetting
from reviewpulse.places import PlaceConfig, load_places

Kind = Literal["reply", "post"]
RULES_HEADING = "Hard rules"

# Shared default tone for every café; each café can save its own edit.
DEFAULT_REPLY_VOICE = (
    "Warm, friendly and concise, never corporate. "
    'Sign off as "Zespół {name}" in Polish or "The {name} team" in English.'
)


def brand_name(place: PlaceConfig) -> str:
    """The name a café signs with: its chain's name if it belongs to one, else its own name."""
    return place.chain.name if place.chain else place.name


def default_instructions(location_key: str, kind: Kind) -> str:
    place = load_places().by_key(location_key)
    if kind == "post":
        return prompts.load("post_style").strip()
    return DEFAULT_REPLY_VOICE.format(name=brand_name(place))


def locked_rules(location_key: str, kind: Kind) -> str:
    """The hard-rules section of the prompt template, as shown (read-only) to the owner."""
    places = load_places()
    places.by_key(location_key)  # raises KeyError with the list of known keys
    template = prompts.load(kind)
    rules = template[template.index(RULES_HEADING) :]
    offers = ", ".join(places.brand.allowed_offers)
    return rules.replace("{contact_email}", places.brand.contact_email).replace("{allowed_offers}", offers or "none")


def _row(s: Session, location_key: str, kind: Kind) -> tuple[Location, PromptSetting | None]:
    load_places().by_key(location_key)  # raises KeyError with the list of known keys
    loc = s.scalar(select(Location).where(Location.key == location_key))
    return loc, s.get(PromptSetting, (loc.id, kind))


def get_instructions(s: Session, location_key: str, kind: Kind) -> tuple[str, bool]:
    """(instructions in effect, whether the owner has customised them)."""
    _, row = _row(s, location_key, kind)
    if row:
        return row.text, True
    return default_instructions(location_key, kind), False


def save_instructions(s: Session, location_key: str, kind: Kind, text: str) -> None:
    loc, row = _row(s, location_key, kind)
    if row:
        row.text = text.strip()
    else:
        s.add(PromptSetting(location_id=loc.id, kind=kind, text=text.strip()))


def reset_instructions(s: Session, location_key: str, kind: Kind) -> None:
    _, row = _row(s, location_key, kind)
    if row:
        s.delete(row)
