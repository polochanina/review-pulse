"""Helpers shared by the Streamlit pages. Nothing here renders at import time."""

from __future__ import annotations

import re

import httpx
import streamlit as st

from reviewpulse.config import get_settings

APP_TITLE = "Review monitoring"
BLUE, ORANGE, GREEN = "#257de0", "#f47230", "#00b894"
PERIODS = [30, 90, 180, 365]

# st.Page objects by name, filled by app.py on every run; st.switch_page needs the object itself.
PAGES: dict = {}


KEY_STATE = "anthropic_key"  # the applied key; lives only in the visitor's Streamlit session
# API calls that run an LLM: POST /chat, /reports, /posts, /reviews/<id>/draft, /reviews/<id>/dispute, ...
_AI_CALL = re.compile(r"^/(chat|reports|posts|retag)$|^/reviews/[^/]+/(draft|dispute)$")


def has_ai_key() -> bool:
    """The visitor typed a key. The UI never falls back to a server key (e.g. from .env)."""
    return bool(st.session_state.get(KEY_STATE))


def apply_key(key: str) -> str | None:
    """Keep the key for this session if Anthropic accepts it. Returns an error message otherwise."""
    st.session_state.pop(KEY_STATE, None)
    if not key:
        return "Enter a key first."
    try:
        r = httpx.get(f"{get_settings().api_url}/key/check", headers={"X-Anthropic-Key": key}, timeout=30)
    except (httpx.HTTPError, UnicodeEncodeError):
        return "Could not check the key. Please try again."
    if r.status_code == 401:
        return "Anthropic rejected this key. Check that you copied all of it."
    if r.status_code != 200:
        return "Could not check the key. Please try again."
    st.session_state[KEY_STATE] = key
    return None


@st.cache_resource
def _client() -> httpx.Client:
    """One client for the whole process: building one per call costs about 0.2 s.
    It is shared by all visitors, so their keys go on each request, never on the client."""
    return httpx.Client(timeout=300)


def _request(method: str, path: str, **kw) -> httpx.Response:
    key = st.session_state.get(KEY_STATE)
    if key:
        kw["headers"] = {**kw.get("headers", {}), "X-Anthropic-Key": key}
    return _client().request(method, f"{get_settings().api_url}{path}", **kw)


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


DEFAULT_LOCATION_KEY = "knitted-coffee"  # preselected in the location selector; is_target (brand) is unchanged


def selected() -> dict:
    """The location the owner is working on (top right selector; every page follows it)."""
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


def period_control() -> int:
    """Period switch in days. The choice is kept when moving between pages."""
    # Re-assigning stops Streamlit from dropping the widget's value on a page without it.
    st.session_state["period"] = st.session_state.get("period") or PERIODS[0]
    # Clicking the active segment clears it, hence the fallback.
    return st.segmented_control("Period", PERIODS, key="period", format_func=lambda d: f"{d} days") or PERIODS[0]


def stars(rating: int) -> str:
    return "★" * rating + "☆" * (5 - rating)


def topic_label(aspect: str) -> str:
    return aspect.replace("_", " ").capitalize()
