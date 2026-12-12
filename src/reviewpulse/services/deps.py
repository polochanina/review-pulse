"""FastAPI dependencies shared by the routers."""

from __future__ import annotations

from fastapi import HTTPException

from reviewpulse.config import get_settings


def not_in_public_demo() -> None:
    """Guard for routes that change the shared review data (imports, tagging, manual edits)."""
    if get_settings().public_demo:
        raise HTTPException(403, "Disabled in the public demo: the review data is read-only.")
