"""About page: documentation of what the project does and how it is built."""

from __future__ import annotations

import streamlit as st

from reviewpulse.config import ROOT
from reviewpulse.services.ui.common import APP_TITLE

GITHUB_URL = "https://github.com/polochanina/review-pulse"
DEMO_URL = "https://re-4b34f3dc230f4b2a91f6d0c34ecee1d5.ecs.us-east-1.on.aws"
DIAGRAM = ROOT / "docs" / "app_diagram.png"

OVERVIEW = """
This is a demo of brand reputation monitoring based on customer reviews. It collects Google reviews, analyses them
with an LLM, and helps a business track its reputation, compare itself with competitors and respond to feedback.

For the proof of concept, I selected several cafés in my neighbourhood. The location selector in the top right corner
sets which café the pages show.

It is a small proof of concept, not a finished product, so it rests on simplifying assumptions and a limited scope.
"""

FEATURES = """
| Page | What it does |
|---|---|
| 📊 **Overview** | Rating, rank and a side-by-side table of competitors (with all-time Google and chain ratings), \
praise and complaints by topic, and the monthly rating trend. |
| ✉️ **Review inbox** | Reviews that need a reply, ordered by priority. Drafts replies using per-café instructions, \
for a person to edit and approve. |
| 🚩 **Suspicious reviews** | Lists possible fake reviews with the reason each was flagged, \
for you to report or dismiss. |
| 📄 **Generate report** | Written summary of the last 7, 30 or 90 days, with PDF export. \
Numbers in the text are checked \
against the data. |
| 💬 **Chat** | Chat about the reviews in plain language. Each answer lists the tool calls behind it. |
| 📣 **Generate social post** | Drafts social posts from guest praise. Each claim is linked to a source review. |
| 🗂️ **Review dashboard** | All reviews as a table, with filters, editing of AI tags and CSV export. |

Nothing is published automatically. Replies and posts require approval, and \
reporting a review only records your decision.
"""

ARCHITECTURE = """
```
ops scripts (run by hand)
  Outscraper / saved files ──► ingest + dedupe ──► LLM tagger (Haiku) ──┐
                                                                        ▼
Streamlit UI ──HTTP──► FastAPI ─┬─ agent (LangGraph ReAct, 6 tools) ──► SQLite
   (:8501)              (:8000) ├─ reports: write → check numbers → rewrite
                                ├─ reply drafts (brand voice, locked rules)
                                ├─ social posts: every claim quotes a review
                                ├─ dispute assistant (API only)
                                └─ shared analytics queries (read side)
                                        │
                                        └──► Claude (Sonnet) via llm.py
```

- **One boundary.** The UI only calls the API over HTTP and never touches the database.
- **One read layer.** The dashboard, reports and agent tools reuse the same analytics queries, so the numbers agree
  everywhere and the agent never writes SQL.
- **Ingestion is offline.** Reviews are fetched and tagged by scripts, so the app itself makes no scraping calls.
- **Checks around the LLM.** Reports and posts are verified against the data in code, and rewritten once if a
  number or claim is unsupported.
- **Deployment.** The public demo runs as one container on AWS ECS (Terraform), read-only, with reviewer names
  removed from the database.
"""

STACK = """
| Area | Technology |
|---|---|
| Language | Python |
| UI | Streamlit |
| API | FastAPI |
| Database | SQLite |
| LLM | Claude: Haiku for tagging, Sonnet for the agent, reports and replies |
| Agent | LangGraph |
| Review source | Google Maps via Outscraper, or saved files |
| Evaluation | pytest, deepeval |
| Tracing | Langfuse (optional) |
| Hosting | AWS ECS, Terraform |
"""

HOW_IT_WORKS = """
1. **Ingestion**: reviews are fetched and loaded into the database by running scripts by hand, not from the app.
   Loading again adds new reviews and refreshes owner replies.
2. **Tagging**: the LLM returns structured output for each review: sentiment overall and per topic, urgency,
   whether it needs a reply and whether it looks suspicious.
3. **Agent**: a ReAct loop with a fixed set of typed tools. It does not write SQL.
4. **Reports and posts**: generated text is checked for unsupported numbers or claims, and rewritten once if the
   check fails.
5. **Fake review detection**: the tagger flags suspicious reviews, and rules find bursts of low ratings and
   near-identical texts. The owner reports or dismisses them.
6. **Evals**: tagging, the agent, replies, reports, disputes and posts are each tested against example cases.
"""

OUT_OF_SCOPE = """
Left out on purpose, to keep the demo focused on the AI features. How each could be done in a real product:

- **Live review feed and alerts**: a scheduled job polls the review sources, tags new reviews and sends email or push
  alerts on urgent reviews and rating drops.
- **Production storage**: replace the SQLite file baked into the container with a managed Postgres database
  (Amazon RDS) for reviews, tags and drafts, and keep raw scraped files and exported PDF reports in S3. An SQS queue
  between ingestion and tagging would let each part scale and retry on its own.
- **Publishing replies and posts**: connect the owner's Google Business Profile and social accounts through OAuth,
  and post approved drafts through each platform's API.
- **Submitting removal requests**: once the owner approves the drafted dispute, open Google's review removal form
  with the text ready to paste, and track each request's status in the app.
- **User accounts, roles and multi-tenancy**: add authentication with per-organization data isolation and roles such
  as owner, manager and agency.
- **ROI and listing analytics**: pull views, calls and searches from the Google Business Profile and join them with
  the owner's sales data to link reputation to revenue.
- **RAG over business documents** (house rules, menu and allergen info, refund policy, local food and consumer
  regulations): index the owner's documents in a vector store and retrieve the relevant passages into the reply and
  dispute prompts, so answers cite the café's actual policies.
"""


def about_page():
    st.title(APP_TITLE)
    st.subheader("About this project")
    st.markdown(OVERVIEW)
    st.markdown(f"Source code: [GitHub]({GITHUB_URL}) · Live demo: [AWS]({DEMO_URL})")
    if DIAGRAM.exists():
        st.image(str(DIAGRAM), use_container_width=True)
    for title, body in (
        ("Features", FEATURES),
        ("Architecture", ARCHITECTURE),
        ("Tech stack", STACK),
        ("How it works", HOW_IT_WORKS),
        ("Out of scope", OUT_OF_SCOPE),
    ):
        st.subheader(title)
        st.markdown(body)
