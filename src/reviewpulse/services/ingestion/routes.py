"""Tagging endpoint. Reviews are fetched and loaded only by hand, with the scripts in ops/."""

from __future__ import annotations

from fastapi import APIRouter, Depends

from reviewpulse.services.deps import not_in_public_demo
from reviewpulse.services.tagging import tag_pending

router = APIRouter(tags=["ingestion"], dependencies=[Depends(not_in_public_demo)])


@router.post("/retag")
def retag(location_key: str | None = None) -> dict:
    return {"tagged": tag_pending(location_key)}
