"""Loads the hardcoded brand + locations config (config/places.yaml)."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

import yaml
from pydantic import BaseModel

from reviewpulse.config import get_settings


class Brand(BaseModel):
    name: str
    city: str
    voice: str
    contact_email: str
    allowed_offers: list[str] = []


class ChainConfig(BaseModel):
    """The larger chain a location belongs to; used to look up the chain's current Google rating."""

    name: str
    query: str  # Google Maps text search that lists the branches
    match: str  # a search result is a branch if its name contains this (case-insensitive)


class PlaceConfig(BaseModel):
    key: str
    name: str
    google_id: str
    is_target: bool = False
    chain: ChainConfig | None = None


class PlacesConfig(BaseModel):
    brand: Brand
    locations: list[PlaceConfig]

    def by_key(self, key: str) -> PlaceConfig:
        for loc in self.locations:
            if loc.key == key:
                return loc
        raise KeyError(f"Unknown location '{key}'. Known: {[x.key for x in self.locations]}")

    @property
    def target(self) -> PlaceConfig:
        return next(x for x in self.locations if x.is_target)


@lru_cache
def load_places(path: Path | None = None) -> PlacesConfig:
    path = path or get_settings().places_file
    return PlacesConfig.model_validate(yaml.safe_load(Path(path).read_text(encoding="utf-8")))
