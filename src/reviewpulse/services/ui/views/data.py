"""Data page: the numbers behind generated reports, and a filterable, editable table of every review.
Both export CSV."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from reviewpulse.config import get_settings
from reviewpulse.models import Aspect, Sentiment, Urgency
from reviewpulse.services.ui.common import api, header, selected, topic_label

SENTIMENTS = ["positive", "mixed", "neutral", "negative"]
URGENCIES = ["high", "medium", "low"]
REPLY_STATUSES = ["needs reply", "draft", "approved draft", "replied", "no reply needed"]
TOPIC_OPTIONS = {f"{topic_label(a)}: {v.value}": (a.value, v.value) for a in Aspect for v in Sentiment}
# Editable table column -> field of the update request.
EDITABLE = {
    "Reply": "reply",
    "Reply status": "reply_status",
    "Topics": "topics",
    "Sentiment": "sentiment",
    "Urgency": "urgency",
    "Suspicious": "suspicious",
}

HISTORY_COLUMNS = {
    "created": "Created",
    "cafe": "Café",
    "period_start": "From",
    "period_end": "To",
    "reviews": "Reviews",
    "avg_rating": "Avg rating",
    "rating_change": "Rating change",
    "positive_pct": "Positive %",
    "negative_pct": "Negative %",
    "reply_rate_pct": "Reply rate %",
    "open_replies": "Open replies",
    "high_urgency": "High urgency",
    "suspicious": "Suspicious",
    "numbers_checked": "Numbers verified",
}


def to_csv(df: pd.DataFrame) -> bytes:
    """CSV that Excel reads correctly (BOM for Polish letters). Review text is untrusted, so cells that a
    spreadsheet would run as a formula are prefixed with an apostrophe."""
    safe = df.map(lambda v: f"'{v}" if isinstance(v, str) and v.startswith(("=", "+", "-", "@")) else v)
    return safe.to_csv(index=False).encode("utf-8-sig")


def data_page():
    header("Data", "Report metrics and all reviews as tables you can filter and export.")
    reports_tab, reviews_tab = st.tabs(["Report data", "Review explorer"])
    with reports_tab:
        _report_data()
    with reviews_tab:
        _review_explorer()


def _report_data():
    history = api("GET", "/reports/history")
    if not history:
        st.info("No reports yet. Generate one on the Reports page.")
        return
    df = pd.DataFrame(history)[list(HISTORY_COLUMNS)].rename(columns=HISTORY_COLUMNS)
    st.markdown("**All reports**")
    st.dataframe(df, hide_index=True, use_container_width=True)
    st.download_button("Download CSV", to_csv(df), "report-history.csv", "text/csv", key="csv-history")

    st.markdown("**The numbers behind one report**")
    labels = {
        r["report_id"]: f"{r['created']} · {r['cafe']} · {r['period_start']} → {r['period_end']}" for r in history
    }
    report_id = st.selectbox("Report", list(labels), format_func=labels.get)
    stats = api("GET", f"/reports/{report_id}/data")
    target = stats.get("target", {})

    left, right = st.columns([1, 2])
    with left:
        st.caption("Star ratings")
        ratings = target.get("rating_distribution", {})
        st.dataframe([{"Stars": k, "Reviews": v} for k, v in sorted(ratings.items(), reverse=True)], hide_index=True)
    with right:
        st.caption("Topics")
        _table(
            [
                {
                    "Topic": topic_label(a),
                    "Mentions": v["mentions"],
                    "Praise": v["positive"],
                    "Complaints": v["negative"],
                    "Complaint %": v["negative_share_pct"],
                }
                for a, v in target.get("aspects", {}).items()
            ]
        )
    st.caption("Competitors in the same period")
    _table(
        [
            {"Café": c["name"], "Reviews": c["review_count"], "Avg rating": c["avg_rating"]}
            for c in stats.get("competitors", [])
        ]
    )
    st.caption("Monthly trend")
    _table(
        [
            {"Month": m["month"], "Reviews": m["review_count"], "Avg rating": m["avg_rating"]}
            for m in stats.get("monthly_trend", [])
        ]
    )


def _table(rows: list[dict]):
    if rows:
        st.dataframe(rows, hide_index=True, use_container_width=True)
    else:
        st.caption("No data.")


def _review_explorer():
    rows = api("GET", "/reviews/table")
    if not rows:
        st.info("No reviews yet.")
        return
    df = pd.DataFrame(rows)
    topics = sorted({t for row in rows for t in row["topics"]})

    c = st.columns(3)
    cafes = c[0].multiselect("Café", sorted(df["cafe"].unique()), default=[selected()["name"]], placeholder="All cafés")
    ratings = c[1].multiselect("Rating", [5, 4, 3, 2, 1], placeholder="All ratings")
    topic = c[2].multiselect("Topic", topics, format_func=topic_label, placeholder="All topics")
    c = st.columns(3)
    sentiment = c[0].multiselect("Sentiment", SENTIMENTS, placeholder="All")
    urgency = c[1].multiselect("Urgency", URGENCIES, placeholder="All")
    status = c[2].multiselect("Reply status", REPLY_STATUSES, placeholder="All")
    c = st.columns([2, 1], vertical_alignment="bottom")
    query = c[0].text_input("Search the review text")
    only_suspicious = c[1].toggle("Only suspicious")

    mask = pd.Series(True, index=df.index)
    for column, chosen in (
        ("cafe", cafes),
        ("rating", ratings),
        ("sentiment", sentiment),
        ("urgency", urgency),
        ("reply_status", status),
    ):
        if chosen:
            mask &= df[column].isin(chosen)
    if topic:
        mask &= df["topics"].map(lambda t: any(x in t for x in topic))
    if query:
        mask &= df["text"].str.contains(query, case=False, regex=False)
    if only_suspicious:
        mask &= df["suspicious"]
    found = df[mask]

    table = pd.DataFrame(
        {
            "Date": found["date"],
            "Café": found["cafe"],
            "Rating": found["rating"],
            "Review": found["text"],
            "Reply": found["reply"],
            "Reply status": found["reply_status"],
            "Topics": found["topics"].map(lambda t: [f"{topic_label(k)}: {v}" for k, v in t.items()]),
            "Sentiment": found["sentiment"],
            "Urgency": found["urgency"],
            "Suspicious": found["suspicious"],
            "Sample": found["sample"],
        }
    )
    average = f" · average ★ {found['rating'].mean():.2f}" if len(found) else ""
    st.caption(f"{len(found)} of {len(df)} reviews{average}")
    _editor(table, found["review_id"].tolist())
    export = table.assign(Topics=table["Topics"].map(", ".join))
    st.download_button("Download CSV", to_csv(export), "reviews.csv", "text/csv", key="csv-reviews")


def _editor(table: pd.DataFrame, review_ids: list[str]):
    st.caption(
        f"Double-click a cell to edit: {', '.join(EDITABLE)}. Then click **Save changes** "
        "(changing a filter discards unsaved edits). Nothing is posted to Google: "
        "use **replied** once you have published a reply there yourself."
    )
    if get_settings().public_demo:
        st.caption("Read-only in the public demo.")
        st.dataframe(table, hide_index=True, use_container_width=True)
        return
    if message := st.session_state.pop("review-saved", None):
        st.success(message)
    # Edits are tracked by row position, so a different set of rows needs a fresh editor.
    version = st.session_state.get("review-editor-version", 0)
    key = f"review-editor-{version}-{hash(tuple(review_ids))}"
    st.data_editor(
        table,
        key=key,
        hide_index=True,
        use_container_width=True,
        disabled=[c for c in table.columns if c not in EDITABLE],
        column_config={
            "Review": st.column_config.TextColumn(width="large"),
            "Reply": st.column_config.TextColumn(width="large", max_chars=4000),
            "Reply status": st.column_config.SelectboxColumn(options=REPLY_STATUSES, required=True),
            "Topics": st.column_config.MultiselectColumn(options=list(TOPIC_OPTIONS), width="medium"),
            "Sentiment": st.column_config.SelectboxColumn(options=[s.value for s in Sentiment], required=True),
            "Urgency": st.column_config.SelectboxColumn(options=[u.value for u in Urgency], required=True),
        },
    )
    edits = st.session_state[key]["edited_rows"]
    label = f"Save changes ({len(edits)})" if edits else "Save changes"
    if st.button(label, type="primary", disabled=not edits):
        _save(edits, review_ids, version)


def to_update(changes: dict) -> dict:
    """One edited table row as an API request body. Raises ValueError if a topic is picked twice."""
    body = {EDITABLE[column]: value for column, value in changes.items()}
    if "topics" in body:
        picked = [TOPIC_OPTIONS[label] for label in body["topics"] or []]
        body["topics"] = dict(picked)
        if len(body["topics"]) < len(picked):
            raise ValueError("Give each topic only one sentiment.")
    if "reply" in body:
        body["reply"] = body["reply"] or ""  # a cleared cell removes the reply
    return body


def _save(edits: dict, review_ids: list[str], version: int):
    try:
        updates = [(review_ids[int(row)], to_update(changes)) for row, changes in edits.items()]
    except ValueError as e:
        st.error(str(e))
        return
    for review_id, body in updates:
        api("PATCH", f"/reviews/{review_id}", json=body)
    st.cache_data.clear()
    st.session_state["review-editor-version"] = version + 1
    st.session_state["review-saved"] = f"Saved {len(updates)} review(s)."
    st.rerun()
