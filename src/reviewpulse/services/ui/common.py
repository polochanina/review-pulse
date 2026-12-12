"""Helpers shared by the Streamlit pages. Nothing here renders at import time."""

from __future__ import annotations

import os
import re

import httpx
import streamlit as st

from reviewpulse.config import get_settings

APP_TITLE = "Review monitoring"
BLUE, ORANGE, GREEN = "#257de0", "#f47230", "#00b894"

# st.Page objects by name, filled by app.py on every run; st.switch_page needs the object itself.
PAGES: dict = {}


KEY_STATE = "anthropic_key"  # the visitor's own key; lives only in their Streamlit session
# API calls that run an LLM: POST /chat, /reports, /posts, /reviews/<id>/draft, /reviews/<id>/dispute, ...
_AI_CALL = re.compile(r"^/(chat|reports|posts|ingest|retag)$|^/reviews/[^/]+/(draft|dispute)$")


def server_has_key() -> bool:
    """ANTHROPIC_API_KEY is set on the server (local runs read it from .env)."""
    get_settings()  # loads .env into the environment
    return bool(os.environ.get("ANTHROPIC_API_KEY"))


def has_ai_key() -> bool:
    """A key is available: the server's, or the one the visitor typed."""
    return bool(st.session_state.get(KEY_STATE)) or server_has_key()


def _request(method: str, path: str, **kw) -> httpx.Response:
    key = st.session_state.get(KEY_STATE)
    if key:
        kw["headers"] = {**kw.get("headers", {}), "X-Anthropic-Key": key}
    return httpx.request(method, f"{get_settings().api_url}{path}", timeout=300, **kw)


def api(method: str, path: str, **kw):
    if method == "POST" and _AI_CALL.match(path) and not has_ai_key():
        st.info("This feature uses Claude. Enter your Anthropic API key in the sidebar to use it.")
        st.stop()
    try:
        r = _request(method, path, **kw)
    except httpx.HTTPError as e:
        st.error(f"API unreachable: {get_settings().api_url} ({e})")
        st.stop()
    if r.status_code >= 400:
        st.error(f"{r.status_code}: {r.text}")
        st.stop()
    return r.json()


def api_bytes(path: str) -> bytes:
    """A file from the API, for download buttons (Streamlit ignores st.* calls made while downloading)."""
    r = _request("GET", path)
    r.raise_for_status()
    return r.content


@st.cache_data(ttl=30)
def locations() -> list[dict]:
    return api("GET", "/locations")


DEFAULT_LOCATION_KEY = "knitted-coffee"  # preselected in the sidebar; is_target (brand) is unchanged


def selected() -> dict:
    """The location the owner is working on (sidebar selector; every page follows it)."""
    locs = locations()
    key = st.session_state.get("location_key")
    return (
        next((x for x in locs if x["location_key"] == key), None)
        or next((x for x in locs if x["location_key"] == DEFAULT_LOCATION_KEY), None)
        or next((x for x in locs if x["is_target"]), locs[0])
    )


def header(section: str, details: str):
    """Same neutral title on every page, followed by what is currently selected."""
    loc = selected()
    st.title(APP_TITLE)
    st.subheader(f"{section} · 📍 {loc['name']}")
    facts = [f"{loc['reviews_in_db']} reviews on record"]
    if loc["avg_rating_all_time"] is not None:
        facts.append(f"★ {loc['avg_rating_all_time']} all-time")
    st.caption(f"{' · '.join(facts)}  \n{details}")
    if loc["synthetic"]:
        st.caption("Sample data: these reviews are made-up examples, not real guest feedback.")
    if loc["sample_count"]:
        st.caption(
            f"🧪 Includes {loc['sample_count']} made-up sample reviews. "
            f"Rating without them: ★ {loc['avg_rating_without_samples']}. "
            "Remove them with `python ops/sample_fakes.py --remove`."
        )


def stars(rating: int) -> str:
    return "★" * rating + "☆" * (5 - rating)


def topic_label(aspect: str) -> str:
    return aspect.replace("_", " ").capitalize()
