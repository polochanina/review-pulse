"""Suspicious reviews: why each was flagged, and whether the owner reported or dismissed it.

Report and Dismiss only record the decision; nothing is sent to Google.
"""

from __future__ import annotations

import streamlit as st

from reviewpulse.services.ui.common import api, header, selected, stars

_HANDLED = ("reported", "dismissed")
# Streamlit puts a container's key into its CSS class, so handled cards can be styled by their status.
_CARD_STYLE = """<style>
[class*="st-key-card-reported-"] { background: rgba(255, 43, 43, 0.09); }
[class*="st-key-card-dismissed-"] { filter: grayscale(1); }
[class*="st-key-card-dismissed-"] * { color: #8c8c8c !important; }
</style>"""


def disputes_page():
    header("Suspicious reviews", "Reviews that may be fake or break Google's content policy.")
    st.info(
        "**Report** and **Dismiss** record your decision here; nothing is sent to Google. "
        "A review that is only negative or unfair can't be removed: reply to it instead."
    )
    key = selected()["location_key"]
    focus = st.session_state.get("dispute_review_id")  # set by "Report review" in the inbox
    real, generated = _load(key, focus)
    real_open, generated_open = _waiting(real, generated, focus)

    st.markdown(f"**{len(real_open) + len(generated_open)} waiting for you**")
    for item in real_open:
        _real_card(item)
    if generated_open:
        st.markdown("#### Generated examples (not real reviews)")
        st.caption("Made up for the demo. They are not counted in ratings, reports, chat or the inbox.")
        for item in generated_open:
            _generated_card(item)

    real_done = [x for x in real if _status(x) in _HANDLED]
    generated_done = [x for x in generated if x["status"] in _HANDLED]
    if real_done or generated_done:
        st.html(_CARD_STYLE)
        with st.expander(f"Reported and dismissed ({len(real_done) + len(generated_done)})"):
            for item in real_done:
                _real_card(item)
            for item in generated_done:
                _generated_card(item)


def waiting_counts(key: str) -> tuple[int, int]:
    """How many real and generated reviews wait for the owner on this page (the Overview banner shows the sum)."""
    real_open, generated_open = _waiting(*_load(key))
    return len(real_open), len(generated_open)


def _load(key: str, focus: str | None = None) -> tuple[list[dict], list[dict]]:
    real = api("GET", f"/locations/{key}/suspects", params={"include": focus} if focus else None)
    return real, api("GET", f"/locations/{key}/generated-reviews")


def _waiting(real: list[dict], generated: list[dict], focus: str | None = None) -> tuple[list[dict], list[dict]]:
    return (
        [x for x in real if _status(x) not in _HANDLED and (x["flagged"] or x["review_id"] == focus)],
        [x for x in generated if x["status"] not in _HANDLED],
    )


def _status(item: dict) -> str | None:
    return item["case"]["status"] if item["case"] else None


def _real_card(item: dict):
    rid = item["review_id"]
    with st.container(border=True, key=f"card-{_status(item)}-{rid}"):
        st.markdown(f"**{stars(item['rating'])}** · {item['date']}")
        st.write(item["text"] or "_(rating only)_")

        reasons = ([item["suspicious_reason"] or "Tagged as suspicious."] if item["tagged_suspicious"] else []) + item[
            "signals"
        ]
        if reasons:
            st.markdown("**Why it was flagged**  \n" + "  \n".join(f"• {r}" for r in reasons))
        else:
            st.caption("Not flagged automatically; you opened it from the inbox.")

        reported_at = item["case"]["reported_at"] if item["case"] else None
        _decision(rid, f"/reviews/{rid}/dispute/status", _status(item), reported_at)


def _generated_card(item: dict):
    rid = item["review_id"]
    with st.container(border=True, key=f"card-{item['status']}-{rid}"):
        st.markdown(f"**{stars(item['rating'])}** · {item['date']} · :orange-badge[GENERATED] · :red-badge[FAKE]")
        st.write(item["text"])
        st.markdown(f"**Why it is fake:** {item['fake_reason']}")
        if item["signals"]:
            st.caption("Automatic signals: " + "; ".join(item["signals"]))
        _decision(rid, f"/generated-reviews/{rid}/status", item["status"], item["handled_on"])


def _decision(rid: str, path: str, status: str | None, handled_on: str | None):
    """The two buttons, or what was decided."""
    if status == "reported":
        st.markdown(f"Marked as reported on {handled_on}.")
        return
    if status == "dismissed":
        st.caption("Dismissed.")
        return
    report_col, dismiss_col, _ = st.columns([1, 1, 3])
    if report_col.button("Report", key=f"report-{rid}", type="primary", use_container_width=True):
        _record(path, "reported")
    if dismiss_col.button("Dismiss", key=f"dismiss-{rid}", use_container_width=True):
        _record(path, "dismissed")


def _record(path: str, status: str):
    api("POST", path, json={"status": status})
    st.rerun()
