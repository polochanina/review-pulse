"""Suspicious reviews: why each was flagged, whether it breaks Google's policy, and the removal request."""

from __future__ import annotations

import streamlit as st

from reviewpulse.services.ui.common import PAGES, api, header, selected, stars, topic_label

GOOGLE_HELP_URL = "https://support.google.com/business/answer/4596773"


def disputes_page():
    header("Suspicious reviews", "Reviews that may be fake or break Google's content policy.")
    st.info(
        "The assistant prepares the removal request; you submit it to Google yourself. "
        "A review that is only negative or unfair can't be removed: reply to it instead."
    )
    key = selected()["location_key"]
    focus = st.session_state.get("dispute_review_id")  # set by "Report review" in the inbox
    items = api("GET", f"/locations/{key}/suspects", params={"include": focus} if focus else None)
    if not items:
        st.success("No suspicious reviews for this café 🎉")
        return
    waiting = [x for x in items if x["is_open"] or x["review_id"] == focus]
    handled = [x for x in items if x not in waiting]
    st.markdown(f"**{sum(x['is_open'] for x in items)} waiting for you**")
    for item in waiting:
        _card(item)
    if handled:
        with st.expander(f"Already handled ({len(handled)})"):
            for item in handled:
                _card(item)


def _card(item: dict):
    case = item["case"]
    rid = item["review_id"]
    with st.container(border=True):
        badges = " · :orange-badge[SAMPLE]" if item["is_sample"] else ""
        st.markdown(f"**{stars(item['rating'])}** · {item['date']}{badges}")
        st.write(item["text"] or "_(rating only)_")

        reasons = ([item["suspicious_reason"] or "Tagged as suspicious."] if item["tagged_suspicious"] else []) + item[
            "signals"
        ]
        if reasons:
            st.markdown("**Why it was flagged**  \n" + "  \n".join(f"• {r}" for r in reasons))
        else:
            st.caption("Not flagged automatically; you opened it from the inbox.")

        if case and case["status"] == "reported":
            st.success(f"Marked as reported on {case['reported_at']}.")
            return
        if case and case["status"] == "dismissed":
            st.caption("Dismissed: you decided it is not fake.")
            if st.button("Check again", key=f"again-{rid}"):
                _assess(rid)
            return

        if not case or not case["verdict"]:
            left, right, _ = st.columns([2, 1, 2])
            if left.button("Check against Google policy", key=f"check-{rid}", type="primary", use_container_width=True):
                _assess(rid)
            _dismiss_button(right, rid)
        elif case["verdict"] == "report":
            _report_verdict(rid, case)
        else:
            _reply_verdict(rid, case)


def _assess(review_id: str):
    with st.spinner("Checking the review against Google's content policy…"):
        api("POST", f"/reviews/{review_id}/dispute")
    st.rerun()


def _dismiss_button(slot, review_id: str):
    if slot.button("Not fake, dismiss", key=f"dismiss-{review_id}", use_container_width=True):
        api("POST", f"/reviews/{review_id}/dispute/status", json={"status": "dismissed"})
        st.rerun()


def _report_verdict(rid: str, case: dict):
    st.error(f"**Recommendation: report it** · {topic_label(case['category'])} · {case['confidence']} confidence")
    st.write(case["reasoning"])
    for quote in case["evidence"]:
        st.markdown(f"> {quote}")
    request = st.text_area("Removal request (edit before sending)", case["request_text"] or "", key=f"req-{rid}")
    st.caption("Copy it with the button in the corner of this box:")
    st.code(request, language=None, wrap_lines=True)
    help_col, done_col, dismiss_col = st.columns(3)
    help_col.link_button("How to report on Google ↗", GOOGLE_HELP_URL, use_container_width=True)
    if done_col.button("Mark as reported", key=f"done-{rid}", type="primary", use_container_width=True):
        api("POST", f"/reviews/{rid}/dispute/status", json={"status": "reported", "request_text": request})
        st.rerun()
    _dismiss_button(dismiss_col, rid)


def _reply_verdict(rid: str, case: dict):
    st.info(f"**Recommendation: reply, don't dispute**  \n{case['reasoning']}")
    inbox_col, dismiss_col, _ = st.columns([1, 1, 1])
    if inbox_col.button("Go to reply inbox", key=f"inbox-{rid}", use_container_width=True):
        st.switch_page(PAGES["inbox"])
    _dismiss_button(dismiss_col, rid)
