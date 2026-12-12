"""Overview section: the selected café next to every other configured café, chain member or independent."""

from __future__ import annotations

import streamlit as st

from reviewpulse.services.ui.common import api, locations


def competitors_section(key: str, days: int):
    st.subheader("Competitors")
    cafes = [api("GET", f"/locations/{x['location_key']}/stats", params={"days": days}) for x in locations()]
    # The selected café first, then the others by rating; cafés with no reviews in the period go last.
    cafes.sort(key=lambda c: (c["location_key"] != key, -(c["avg_rating"] or 0)))
    st.dataframe(
        [
            {
                "Business": ("📍 " if c["location_key"] == key else "") + c["name"],
                f"Average rating ({days} days)": "–" if c["avg_rating"] is None else f"{c['avg_rating']:.2f}",
                "Reviews": c["review_count"],
                "1–2 ★": c["rating_distribution"]["1"] + c["rating_distribution"]["2"],
                "Owner reply rate": "–" if c["owner_reply_rate_pct"] is None else f"{c['owner_reply_rate_pct']:g}%",
                "All-time on Google": google_rating(c["google_rating"]),
                "Whole chain on Google": chain_rating(c["own_chain"]),
            }
            for c in cafes
        ],
        hide_index=True,
        use_container_width=True,
    )


def google_rating(found: dict | None) -> str:
    if not found:
        return "–"
    count = f" · {found['reviews']:,} ratings" if found["reviews"] else ""
    return f"★ {found['rating']}{count}"


def chain_rating(chain: dict | None) -> str:
    if not chain:
        return "Independent"
    return f"★ {chain['chain_rating']} · {chain['branches']} branches"
