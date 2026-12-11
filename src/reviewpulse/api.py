"""The ReviewPulse HTTP API: one FastAPI app with the ingestion and agent routers."""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI

from reviewpulse.db import init_db
from reviewpulse.services.agent.routes import router as agent_router
from reviewpulse.services.ingestion.routes import router as ingestion_router

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    yield


app = FastAPI(title="ReviewPulse API", lifespan=lifespan)
app.include_router(ingestion_router)
app.include_router(agent_router)


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}
