"""The ReviewPulse HTTP API: one FastAPI app with the ingestion and agent routers."""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager

import anthropic
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse

from reviewpulse.db import init_db
from reviewpulse.llm import check_key, user_api_key
from reviewpulse.services.agent.routes import router as agent_router
from reviewpulse.services.ingestion.routes import router as ingestion_router

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    yield


class UserKeyMiddleware:
    """Make the caller's `X-Anthropic-Key` header available to llm.chat_model for this request only."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        key = next((v.decode() for k, v in scope["headers"] if k == b"x-anthropic-key"), "").strip()
        token = user_api_key.set(key or None)
        try:
            await self.app(scope, receive, send)
        finally:
            user_api_key.reset(token)


app = FastAPI(title="ReviewPulse API", lifespan=lifespan)
app.add_middleware(UserKeyMiddleware)


@app.exception_handler(anthropic.AuthenticationError)
async def invalid_key(_: Request, __: anthropic.AuthenticationError) -> JSONResponse:
    return JSONResponse({"detail": "Invalid or missing Anthropic API key."}, status_code=401)


app.include_router(ingestion_router)
app.include_router(agent_router)


@app.get("/key/check")
def key_check() -> dict:
    """Is the caller's own key accepted by Anthropic? A rejected one gets the 401 above."""
    key = user_api_key.get()
    if not key:
        raise HTTPException(401, "No API key sent.")
    check_key(key)
    return {"status": "ok"}


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}
