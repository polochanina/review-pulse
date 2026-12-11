"""About page: documentation of what the project does and how it is built."""

from __future__ import annotations

import streamlit as st

from reviewpulse.services.ui.common import APP_TITLE

GITHUB_URL = "https://github.com/your-username/your-repo"  # placeholder until the repository is published

OVERVIEW = """
This is a demo of brand reputation monitoring based on customer reviews. It collects Google reviews, analyses them
with an LLM, and helps a business track its reputation, compare itself with competitors and respond to feedback.

For the proof of concept, I selected several cafés in my neighbourhood. The location selector in the sidebar sets
which café the pages show.
"""

FEATURES = """
| Page | What it does |
|---|---|
| 📊 **Overview** | Rating, rank among nearby cafés, praise and complaints by topic, monthly rating trend, and \
comparison with the café's chain, if it has one. |
| 💬 **Ask a question** | Chat about the reviews in plain language. Each answer lists the tool calls behind it. |
| 📄 **Reports** | Written summary of the last 7, 30 or 90 days, with PDF export. Numbers in the text are checked \
against the data. |
| 🗂️ **Data** | Report metrics and all reviews as tables, with filters, editing of AI tags and CSV export. |
| ✉️ **Reply inbox** | Reviews that need a reply, ordered by priority. Drafts replies using per-café instructions, \
for a person to edit and approve. |
| 🚩 **Suspicious reviews** | Lists possible fake reviews, checks them against Google's content policy, and drafts \
a removal request or recommends a reply. |
| 📣 **Social posts** | Drafts Google and Facebook posts from guest praise. Each claim is linked to a source review. |

Nothing is published automatically. Replies and posts require approval, and removal requests are submitted manually.
"""

ARCHITECTURE = """
```
Streamlit UI ──HTTP──► FastAPI ──► SQLite
                          │
                          └──────► Claude (Anthropic API)
```

The UI has no direct database access. The dashboard, reports and agent tools share one set of analytics queries.
"""

STACK = """
| Area | Technology |
|---|---|
| Language | Python |
| UI | Streamlit, Altair |
| API | FastAPI |
| Database | SQLite |
| LLM | Claude: Haiku for tagging and replies, Sonnet for the agent and reports |
| Agent | LangGraph |
| Review source | Google Maps via Outscraper, or saved files |
| Evaluation | pytest, deepeval |
| Tracing | Langfuse (optional) |
"""

HOW_IT_WORKS = """
1. **Ingestion**: reviews are imported and saved to the database. Re-importing updates existing reviews.
2. **Tagging**: the LLM returns structured output for each review: sentiment overall and per topic, urgency,
   whether it needs a reply and whether it looks suspicious.
3. **Agent**: a ReAct loop with a fixed set of typed tools. It does not write SQL.
4. **Reports and posts**: generated text is checked for unsupported numbers or claims, and rewritten once if the
   check fails.
5. **Fake review detection**: rules find bursts of low ratings and near-identical texts, and the LLM assesses
   flagged reviews against Google's policy.
6. **Evals**: tagging, the agent, replies, reports, disputes and posts are each tested against example cases.
"""


def about_page():
    st.title(APP_TITLE)
    st.subheader("About this project")
    st.markdown(OVERVIEW)
    st.markdown(f"Source code: [GitHub]({GITHUB_URL})")
    for title, body in (
        ("Features", FEATURES),
        ("Architecture", ARCHITECTURE),
        ("Tech stack", STACK),
        ("How it works", HOW_IT_WORKS),
    ):
        st.subheader(title)
        st.markdown(body)
