"""Streamlit front-end. Talks to the services over HTTP only (no DB access) - it's just another client."""

from __future__ import annotations

import uuid

import altair as alt
import pandas as pd
import streamlit as st

from reviewpulse.config import get_settings
from reviewpulse.services.ui.common import (
    APP_TITLE,
    BLUE,
    GREEN,
    KEY_STATE,
    ORANGE,
    PAGES,
    api,
    api_bytes,
    header,
    locations,
    selected,
    server_has_key,
    stars,
    topic_label,
)
from reviewpulse.services.ui.views.about import about_page
from reviewpulse.services.ui.views.data import data_page
from reviewpulse.services.ui.views.disputes import disputes_page
from reviewpulse.services.ui.views.posts import posts_page
from reviewpulse.services.ui.views.prompt_editor import prompt_editor

PERIODS = [30, 90, 180, 365]
SOURCES = {"file": "Saved reviews", "outscraper": "Live from Google Maps"}
EXAMPLE_QUESTIONS = [
    "What are guests complaining about?",
    "Which cafe nearby wins on coffee?",
    "Show open complaints about wait time and draft a reply to the worst one.",
]
TREND_FROM = "2026-01"  # first month shown in the monthly rating chart

st.set_page_config(page_title=APP_TITLE, page_icon="📊", layout="wide")


# ------------------------------------------------------------------ pages


def overview():
    loc = selected()
    key = loc["location_key"]
    # The header describes the chosen period, so reserve its place above the period control.
    top = st.container()
    # Clicking the active segment clears it, hence the fallback.
    days = st.segmented_control("Period", PERIODS, default=PERIODS[0], format_func=lambda d: f"{d} days") or PERIODS[0]
    with top:
        header("Overview", f"Showing the last {days} days, compared with nearby competitors.")
    brief = api("GET", f"/locations/{key}/brief", params={"days": days})
    state, competitors = brief["state"], brief["competitors"]
    if brief["open_suspects"]:
        suspicious_banner(brief["open_suspects"])

    # 1. Right now: the owner's immediate overview
    c = st.columns(5)
    c[0].metric(
        "Avg rating",
        state["avg_rating"] or "–",
        state["avg_rating_change"] if state["comparison_available"] else None,
        help=f"Change vs the previous {days} days. Hidden when this location has no reviews that far back.",
    )
    c[1].metric(
        "Competitor avg",
        competitors["avg_rating"] or "–",
        help="Review-weighted average of the nearby competitors, same period.",
    )
    c[2].metric("Rank nearby", f"{competitors['rank']} of {competitors['of']}" if competitors["rank"] else "–")
    c[3].metric("Reviews", state["review_count"])
    c[4].metric("Open: needs reply", state["open_needs_reply"], help=f"{state['high_urgency_open']} high urgency")
    if not state["comparison_available"]:
        st.caption(
            f"No change vs previous period: the first review here is from {state['first_review_date']} "
            f"({state['history_days']} days of history, less than two {days}-day periods)."
        )

    left, right = st.columns(2)
    with left:
        st.subheader("✅ Highlights")
        for h in brief["highlights"] or ["Nothing stands out yet in this period."]:
            st.markdown(f"- {h}")
    with right:
        st.subheader("⚠️ Needs attention")
        attention = [a for a in brief["attention"] if a["kind"] != "suspicious"]  # shown in the banner above
        if not attention:
            st.markdown("- Nothing urgent. 🎉")
        for a in attention:
            st.markdown(f"- {a['text']}  \n  → *{a['action']}*")

    # 2. What this café's own guests like and dislike
    feedback_section(key, days)

    # 3. Each café against the larger chain it belongs to
    chain_section(brief["own_chain"], api("GET", "/compare", params={"days": days}), key)

    # 4. Trend
    st.subheader("Your monthly average rating")
    trend = [t for t in api("GET", f"/locations/{key}/trend", params={"months": 13}) if t["month"] >= TREND_FROM]
    if trend:
        df = pd.DataFrame(trend)
        chart = (
            alt.Chart(df)
            .mark_line(color=BLUE, strokeWidth=2, point=alt.OverlayMarkDef(color=BLUE, size=70, filled=True))
            .encode(
                x=alt.X("month:O", title=None),
                y=alt.Y("avg_rating:Q", title="Avg rating", scale=alt.Scale(domain=[1, 5])),
                tooltip=["month", "avg_rating", "review_count"],
            )
            .properties(height=280)
        )
        if show_as_table("trend-view"):
            table = df.rename(columns={"month": "Month", "avg_rating": "Avg rating", "review_count": "Reviews"})
            st.dataframe(table, hide_index=True, use_container_width=True)
        else:
            st.altair_chart(chart, use_container_width=True)
    else:
        st.info("No reviews yet.")


def show_as_table(key: str) -> bool:
    """Chart / Table switch for data that can be read either way. Chart is the default."""
    choice = st.segmented_control("View", ["Chart", "Table"], default="Chart", key=key, label_visibility="collapsed")
    return choice == "Table"


def suspicious_banner(count: int):
    with st.container(border=True):
        text, action = st.columns([3, 1], vertical_alignment="center")
        text.error(f"🚩 **{count} suspicious review(s)** may be fake or break Google's rules.")
        if action.button("Review and take action", type="primary", use_container_width=True):
            st.session_state.pop("dispute_review_id", None)
            st.switch_page(PAGES["disputes"])


def feedback_section(key: str, days: int):
    """Praise and complaints per topic for one café, the reviews behind them, star spread and reply rate."""
    stats = api("GET", f"/locations/{key}/stats", params={"days": days})
    st.subheader("What guests like and dislike")
    if not stats["review_count"]:
        st.info("No reviews in this period.")
        return
    aspects = stats["aspects"]
    if aspects:
        # Most complained-about first; ties go to the more discussed topic.
        topics = sorted(aspects, key=lambda a: (-aspects[a]["negative"], -aspects[a]["mentions"]))
        if show_as_table("topic-view"):
            topic_table(stats, topics)
        else:
            topic_chart(aspects, topics)
        st.caption("Mixed and neutral mentions are not counted as praise or complaints.")
        topic_reviews(key, days, aspects, topics)
    else:
        st.info("No topics tagged in this period.")
    ratings_and_replies(stats)


def topic_chart(aspects: dict, topics: list[str]):
    rows = [
        {
            "topic": topic_label(a),
            "kind": kind,
            "mentions": aspects[a][field],
            "signed": sign * aspects[a][field],
            "all mentions": aspects[a]["mentions"],
            "mixed": aspects[a]["mixed"],
        }
        for a in topics
        for kind, field, sign in (("Complaints", "negative", -1), ("Praise", "positive", 1))
    ]
    # Same extent on both sides, so bar lengths compare across the zero line.
    extent = max(1, max(r["mentions"] for r in rows))
    chart = (
        alt.Chart(pd.DataFrame(rows))
        .mark_bar(cornerRadiusEnd=4)
        .encode(
            y=alt.Y("topic:N", title=None, sort=[topic_label(a) for a in topics], axis=alt.Axis(labelOverlap=False)),
            x=alt.X(
                "signed:Q",
                title="← complaints · number of mentions · praise →",
                scale=alt.Scale(domain=[-extent, extent]),
                axis=alt.Axis(labelExpr="abs(datum.value)", tickMinStep=1),
            ),
            color=alt.Color(
                "kind:N",
                scale=alt.Scale(domain=["Complaints", "Praise"], range=[ORANGE, GREEN]),
                legend=alt.Legend(orient="top", title=None),
            ),
            tooltip=["topic", "kind", "mentions", "all mentions", "mixed"],
        )
        .properties(height=60 + 34 * len(topics))
    )
    st.altair_chart(chart, use_container_width=True)


def topic_table(stats: dict, topics: list[str]):
    prev = stats["previous_period"]
    rows = []
    for a in topics:
        v = stats["aspects"][a]
        row = {"Topic": topic_label(a), "Praise": v["positive"], "Complaints": v["negative"]}
        if prev:
            before = prev["aspects"].get(a, {}).get("negative", 0)
            row["Complaints before"] = before
            row["Change in complaints"] = f"{v['negative'] - before:+d}" if v["negative"] != before else "no change"
        rows.append(row)
    st.dataframe(rows, hide_index=True, use_container_width=True)
    days = stats["period"]["days"]
    if prev:
        note = (
            f"“Before” is the previous {days} days: {prev['review_count']} review(s) then, {stats['review_count']} now."
        )
    else:
        note = f"Not enough history to compare with the previous {days} days."
    st.caption(note)


def topic_reviews(key: str, days: int, aspects: dict, topics: list[str]):
    st.markdown("**Read the reviews behind a topic**")
    left, right = st.columns([2, 1], vertical_alignment="bottom")
    topic = left.selectbox("Topic", topics, format_func=topic_label)
    options = {"negative": "Complaints", "positive": "Praise"}
    sentiment = (
        right.segmented_control("Show", list(options), default="negative", format_func=options.get) or "negative"
    )
    total = aspects[topic][sentiment]
    if not total:
        st.caption(f"No {options[sentiment].lower()} about {topic_label(topic).lower()} in this period.")
        return
    found = api(
        "GET",
        "/reviews",
        params={"location_key": key, "aspect": topic, "sentiment": sentiment, "days": days, "limit": 25},
    )
    if total > len(found):
        st.caption(f"Showing the latest {len(found)} of {total}.")
    with st.container(height=min(420, 150 * len(found) + 20), border=False):
        for rv in found:
            with st.container(border=True):
                st.markdown(f"**{stars(rv['rating'])}** · {rv['date']}")
                st.write(rv["text"] or "_(rating only)_")
                st.caption(rv["summary_en"] or "")


def ratings_and_replies(stats: dict):
    left, right = st.columns([2, 1])
    with left:
        st.markdown("**Star ratings**")
        df = pd.DataFrame(
            [{"stars": f"{k} ★", "reviews": v} for k, v in stats["rating_distribution"].items()],
        )
        chart = (
            alt.Chart(df)
            .mark_bar(color=BLUE, cornerRadiusEnd=4)
            .encode(
                y=alt.Y("stars:N", title=None, sort="descending"),
                x=alt.X("reviews:Q", title="Number of reviews", axis=alt.Axis(tickMinStep=1)),
                tooltip=["stars", "reviews"],
            )
            .properties(height=180)
        )
        st.altair_chart(chart, use_container_width=True)
    with right:
        rate = stats["owner_reply_rate_pct"]
        st.metric(
            "Reply rate",
            "–" if rate is None else f"{rate:g}%",
            help="Share of reviews with text that had an owner reply at the last import.",
        )
        st.caption(f"{stats['reviews_with_text']} review(s) with text in this period.")


def chain_section(own: dict | None, comp: list[dict], key: str):
    """Current Google ratings: each café next to its chain as a whole. Independent of the period control."""
    chains = [r for r in comp if r["own_chain"]]
    if not chains:
        return
    st.subheader("Compared with the whole chain")
    if own:
        c = st.columns(3)
        c[0].metric("This café on Google", own["location_rating"] or "–", help=f"{own['location_reviews']} reviews")
        c[1].metric(
            f"{own['chain_name']} chain",
            own["chain_rating"],
            help=f"Review-weighted over {own['branches']} branches, {own['chain_reviews']} reviews.",
        )
        c[2].metric("Branches", own["branches"])
    else:
        st.caption("This café is independent: it has no chain to compare with.")
    st.dataframe(
        [
            {
                "Café": ("📍 " if r["location_key"] == key else "") + r["name"],
                "Café rating": r["own_chain"]["location_rating"],
                "Chain rating": r["own_chain"]["chain_rating"],
                "Branches": r["own_chain"]["branches"],
                "Chain reviews": r["own_chain"]["chain_reviews"],
            }
            for r in chains
        ],
        hide_index=True,
        use_container_width=True,
    )
    first = chains[0]["own_chain"]
    note = "Sample numbers. " if first["synthetic"] else ""
    st.caption(f"{note}All-time Google ratings as of {first['as_of']}; the period filter does not apply.")


def chat_page():
    header("Ask a question", "Get answers about this location's reviews in plain language.")
    if "thread_id" not in st.session_state:
        st.session_state.thread_id = str(uuid.uuid4())
        st.session_state.history = []
    if PAGE_CONTROLS.button("New conversation", use_container_width=True):
        st.session_state.thread_id = str(uuid.uuid4())
        st.session_state.history = []

    example = None
    if not st.session_state.history:
        slot = st.empty()
        with slot.container():
            st.markdown("**Try one of these, or type your own below:**")
            for q in EXAMPLE_QUESTIONS:
                if st.button(q):
                    example = q

    for turn in st.session_state.history:
        with st.chat_message(turn["role"]):
            st.markdown(turn["content"])
            if turn.get("tool_calls"):
                with st.expander(f"🔧 {len(turn['tool_calls'])} tool calls"):
                    st.json(turn["tool_calls"])

    typed = st.chat_input("Ask about reviews, ratings, competitors…")
    if prompt := typed or example:
        if not st.session_state.history:
            slot.empty()
        st.session_state.history.append({"role": "user", "content": prompt})
        with st.chat_message("user"):
            st.markdown(prompt)
        with st.chat_message("assistant"), st.spinner("Thinking…"):
            res = api(
                "POST",
                "/chat",
                json={
                    "message": prompt,
                    "thread_id": st.session_state.thread_id,
                    "location_key": selected()["location_key"],
                },
            )
            st.markdown(res["answer"])
            if res["tool_calls"]:
                with st.expander(f"🔧 {len(res['tool_calls'])} tool calls"):
                    st.json(res["tool_calls"])
        st.session_state.history.append(
            {"role": "assistant", "content": res["answer"], "tool_calls": res["tool_calls"]}
        )


def reports_page():
    header("Reports", "Written summaries of a period, with every number checked against the data.")
    key = selected()["location_key"]
    c2, c3 = st.columns([4, 1], vertical_alignment="bottom")
    days = c2.selectbox("Period", [7, 30, 90], index=1, format_func=lambda d: f"last {d} days")
    if c3.button("Generate report", type="primary", use_container_width=True):
        with st.spinner("Gathering data, writing, fact-checking numbers…"):
            api("POST", "/reports", json={"location_key": key, "days": days})
    reports = api("GET", "/reports", params={"location_key": key})
    if not reports:
        st.info("No reports yet. Pick a period and click **Generate report**.")
    for r in reports:
        badge = "✅ all numbers grounded" if r["check_passed"] else f"⚠️ unsupported numbers: {r['unsupported_numbers']}"
        with st.expander(f"{r['created_at'][:16]} · {r['period_start'][:10]} → {r['period_end'][:10]} · {badge}"):
            st.download_button(
                "⬇️ Download PDF",
                data=lambda report_id=r["id"]: api_bytes(f"/reports/{report_id}/pdf"),
                file_name=f"report-{key}-{r['period_end'][:10]}.pdf",
                mime="application/pdf",
                on_click="ignore",
                key=f"pdf-{r['id']}",
            )
            st.markdown(r["content_md"])


def inbox_page():
    header("Reply inbox", "Reviews waiting for a reply. Drafts are never posted automatically.")
    target = selected()
    key = target["location_key"]
    prompt_editor(key, "reply", f"Reply instructions for {target['name']}")
    drafts = {}
    for d in api("GET", "/drafts"):  # newest first
        drafts.setdefault(d["review_id"], d)
    open_reviews = api("GET", f"/locations/{key}/inbox")
    if not open_reviews:
        st.success("No open reviews need a reply 🎉")
    else:
        st.caption("🚩 suspected fake (listed first) · 🔴 high urgency · 🟠 medium · ⚪ low")
    for rv in open_reviews:
        inbox_card(rv, drafts.get(rv["review_id"]))


def inbox_card(rv: dict, draft: dict | None):
    rid = rv["review_id"]
    urgency = "🚩" if rv["is_suspect"] else {"high": "🔴", "medium": "🟠"}.get(rv["urgency"], "⚪")
    topics = ", ".join(f"{topic_label(k).lower()}: {v}" for k, v in rv["aspects"].items()) or "no topics tagged"
    with st.container(border=True):
        badges = " · :red-badge[SUSPECTED FAKE]" if rv["is_suspect"] else ""
        badges += " · :orange-badge[SAMPLE]" if rv["is_sample"] else ""
        badges += " · :green-badge[REPORTED]" if rv["dispute_status"] == "reported" else ""
        st.markdown(f"{urgency} **{stars(rv['rating'])}** · {rv['date']} · {topics}{badges}")
        st.write(rv["text"] or "_(rating only)_")
        st.caption(rv["summary_en"] or "")
        if rv["is_suspect"]:
            why = [rv["suspicious_reason"], *rv["signals"]]
            st.caption("Why: " + "; ".join(w for w in why if w))

        draft_col, report_col, _ = st.columns([1, 1, 3])
        if draft_col.button("Redraft" if draft else "Draft reply", key=f"draft-{rid}", use_container_width=True):
            with st.spinner("Writing a reply…"):
                api("POST", f"/reviews/{rid}/draft")
            st.rerun()
        if report_col.button(
            "🚩 Report review",
            key=f"report-{rid}",
            type="primary" if rv["is_suspect"] else "secondary",
            use_container_width=True,
        ):
            st.session_state["dispute_review_id"] = rid
            st.switch_page(PAGES["disputes"])

        if draft and draft["status"] == "approved":
            st.success(f"Approved: {draft['final_text']}")
        elif draft:
            text = st.text_area("Draft", draft["draft"], key=f"txt-{draft['id']}", height=130)
            if st.button("Approve", key=f"ok-{draft['id']}", type="primary"):
                api("POST", f"/drafts/{draft['id']}/approve", json={"final_text": text})
                st.rerun()


def sidebar():
    with st.sidebar:
        locs = locations()
        names = {x["location_key"]: x["name"] for x in locs}
        st.selectbox(
            "📍 Location",
            list(names),
            index=list(names).index(selected()["location_key"]),
            format_func=names.get,
            key="location_key",
            help="Every page shows data for this location.",
        )
        if not server_has_key():
            st.text_input(
                "Anthropic API key",
                type="password",
                key=KEY_STATE,
                placeholder="sk-ant-…",
                help="Chat, reports and drafts use Claude. Your key stays in this browser session "
                "(never saved) and is sent only to the Anthropic API.",
            )
        if get_settings().public_demo:
            return  # shared review data is read-only online
        with st.expander("Update data"):
            source = st.radio(
                "Source",
                list(SOURCES),
                format_func=SOURCES.get,
                help="Live from Google Maps needs an Outscraper API key.",
            )
            limit = st.number_input("Reviews per location", 10, 1000, 200, step=50)
            if st.button("Import reviews", use_container_width=True):
                with st.spinner("Importing and tagging reviews…"):
                    res = api("POST", "/ingest", json={"source": source, "limit": int(limit)})
                st.cache_data.clear()
                if res.get("tag_error"):
                    st.warning("Reviews saved but not tagged (is ANTHROPIC_API_KEY set?)")
                else:
                    st.success("Reviews imported.")
                st.json(res, expanded=False)


def about_link():
    with st.sidebar:
        st.divider()
        st.page_link(PAGES["about"])


PAGES.update(
    overview=st.Page(overview, title="Overview", icon="📊", default=True),
    chat=st.Page(chat_page, title="Ask a question", icon="💬", url_path="chat"),
    reports=st.Page(reports_page, title="Reports", icon="📄", url_path="reports"),
    data=st.Page(data_page, title="Data", icon="🗂️", url_path="data"),
    inbox=st.Page(inbox_page, title="Reply inbox", icon="✉️", url_path="inbox"),
    disputes=st.Page(disputes_page, title="Suspicious reviews", icon="🚩", url_path="suspicious"),
    posts=st.Page(posts_page, title="Social posts", icon="📣", url_path="posts"),
    # Hidden from the menu: about_link() puts it at the bottom of the sidebar instead.
    about=st.Page(about_page, title="About this project", icon="ℹ️", url_path="about", visibility="hidden"),
)

sidebar()
PAGE_CONTROLS = st.sidebar.container()  # buttons a page adds to the sidebar, kept above the About link
about_link()
pg = st.navigation(list(PAGES.values()))
pg.run()
