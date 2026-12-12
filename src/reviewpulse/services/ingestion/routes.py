"""Ingestion endpoints: pull reviews into the database, then tag them."""

from __future__ import annotations

from dataclasses import asdict
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from reviewpulse.services.deps import not_in_public_demo
from reviewpulse.services.ingestion.pipeline import ingest
from reviewpulse.services.tagging import tag_pending

router = APIRouter(tags=["ingestion"], dependencies=[Depends(not_in_public_demo)])


class IngestRequest(BaseModel):
    location_keys: list[str] | None = None  # None = all configured places
    source: Literal["file", "outscraper"] = "file"
    limit: int = 200


@router.post("/ingest")
def ingest_endpoint(req: IngestRequest) -> dict:
    try:
        results = ingest(req.location_keys, req.source, req.limit)
    except (KeyError, RuntimeError) as e:
        raise HTTPException(400, str(e)) from e
    out: dict = {"results": [asdict(r) for r in results]}
    try:  # tag synchronously; reviews stay saved (and pending) if the LLM is unavailable
        out["tagged"] = tag_pending()
    except Exception as e:
        out["tag_error"] = f"{type(e).__name__}: {e}"
    return out


@router.post("/retag")
def retag(location_key: str | None = None) -> dict:
    return {"tagged": tag_pending(location_key)}
