"""Social posts: draft from guest praise, check where each claim comes from, schedule and approve."""

from __future__ import annotations

from datetime import date, timedelta

import streamlit as st

from reviewpulse.config import get_settings
from reviewpulse.services.ui.common import api, header, selected
from reviewpulse.services.ui.views.prompt_editor import prompt_editor

PLATFORMS = {"google": "Google Business Profile", "facebook": "Facebook"}


def posts_page():
    header("Social posts", "Drafts written from what guests praised. Nothing is published automatically.")
    loc = selected()
    key = loc["location_key"]
    prompt_editor(key, "post", "Writing style for posts")

    left, right = st.columns([3, 1], vertical_alignment="bottom")
    platform = left.radio("Platform", list(PLATFORMS), format_func=PLATFORMS.get, horizontal=True)
    if right.button("Generate post", type="primary", use_container_width=True):
        with st.spinner("Reading recent praise, writing, checking every claim…"):
            api("POST", "/posts", json={"location_key": key, "platform": platform})

    posts = api("GET", "/posts", params={"location_key": key})
    if not posts:
        st.info("No posts yet. Pick a platform and click **Generate post**.")
        return
    drafts = [p for p in posts if p["status"] == "draft"]
    approved = sorted((p for p in posts if p["status"] == "approved"), key=lambda p: p["scheduled_for"] or "")
    if drafts:
        st.subheader("Drafts")
        for p in drafts:
            _draft(p)
    if approved:
        st.subheader("Approved and scheduled")
        for p in approved:
            with st.container(border=True):
                st.markdown(f"📅 **{p['scheduled_for'] or 'No date'}** · {PLATFORMS[p['platform']]}")
                st.code(p["text"], language=None, wrap_lines=True)


def _draft(p: dict):
    with st.container(border=True):
        badge = "✅ every claim traced to a review" if p["check_passed"] else "⚠️ check before using"
        st.markdown(f"**{PLATFORMS[p['platform']]}** · {badge}")
        for issue in p["issues"]:
            st.warning(issue)
        text = st.text_area("Post", p["text"], key=f"post-{p['id']}", height=150)
        with st.expander(f"Where this comes from ({len(p['claims'])} claims)"):
            for c in p["claims"]:
                st.markdown(f"**{c['claim']}**  \n> {c['quote']}  \n_Review from {c.get('date') or 'unknown date'}_")
        when_col, ok_col = st.columns([2, 1], vertical_alignment="bottom")
        today = get_settings().now().date()
        when: date = when_col.date_input(
            "Publish on", today + timedelta(days=1), min_value=today, key=f"when-{p['id']}"
        )
        if ok_col.button("Approve", key=f"approve-{p['id']}", type="primary", use_container_width=True):
            api("POST", f"/posts/{p['id']}/approve", json={"text": text, "scheduled_for": when.isoformat()})
            st.rerun()
