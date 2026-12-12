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

_OTHER_CAFE_VOICE = (
    "Warm, friendly and concise. Thank guests warmly (never by name), refer to the specific thing they mentioned, "
    "never sound corporate. Reply in the language of the review (Polish or English). "
    'Sign off as "Zespół {name}" in Polish or "The {name} team" in English.'
)


def brand_name(place: PlaceConfig) -> str:
    """The name a café signs with: the brand for the owner's café, its own name for the others."""
    return load_places().brand.name if place.is_target else place.name


def default_instructions(location_key: str, kind: Kind) -> str:
    places = load_places()
    place = places.by_key(location_key)
    if kind == "post":
        return prompts.load("post_style").strip()
    if place.is_target:
        return places.brand.voice.strip()
    return _OTHER_CAFE_VOICE.format(name=place.name)


def locked_rules(location_key: str, kind: Kind) -> str:
    """The hard-rules section of the prompt template, as shown (read-only) to the owner."""
    places = load_places()
    template = prompts.load(kind)
    rules = template[template.index(RULES_HEADING) :]
    place = places.by_key(location_key)
    offers = ", ".join(places.brand.allowed_offers) if place.is_target else ""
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
