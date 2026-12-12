# ReviewPulse: notes for Claude Code

ReviewPulse is an AI reputation copilot for multi-location businesses. It is a demo built for an AI engineer interview.
It mirrors a review-management SaaS: review ingestion, LLM tagging, a tool-using agent, LLM reports, brand-voice reply drafts, review disputes and social post drafts.

## Architecture (local POC; the Docker/AWS work is parked in `_archive/`)
- `api.py`: the single FastAPI app on :8000. It mounts the ingestion and agent routers.
- `services/ingestion`: sources and the upsert pipeline, run only by hand from `ops/` (the app and API never fetch or import reviews). Its router has `/retag` only.
- `services/tagging.py`: `tag_pending()` has the LLM return structured `ReviewTags`, written to `review_tags` and `review_aspects`.
- `services/agent`: routes for chat, dashboard reads, reports and drafts. It holds the LangGraph ReAct agent (`graph.py`), the report workflow, a plain write/check/rewrite loop (`report.py`), reply drafting (`replies.py`), the dispute assistant (`disputes.py`) and social posts (`posts.py`).
- `services/ui`: a Streamlit app on :8501 that only talks to the API over HTTP. `app.py` has the original pages, `views/` the newer ones, `common.py` the shared helpers. `main.py` is the entry point: it seeds `local/demo.db` and starts the API in a thread.
- `signals.py` (burst and duplicate-text detection), `prompt_settings.py` (per-café editable prompts; the "Hard rules" section of `reply.md`/`post.md` is never editable), `pdf.py` (report export).
- `analytics.py`: all read-side queries. The agent tools, report and dashboard all reuse it. The agent never writes SQL.
- `llm.py` is the only place that builds chat models.

## Domain
The four configured locations are separate, competing cafés. Three are one branch of a larger chain; for those chains we only hold a current rating snapshot (`chains.py`), no reviews.

## Conventions
- Prompts live in `src/reviewpulse/prompts/*.md`. Treat a prompt change like a code change: run the evals.
- `init_db()` only creates missing tables (no migrations): add a new table rather than a column.
- Made-up fake reviews live only in the `generated_reviews` table (`ops/generated_reviews.py`); never put them in `reviews`. Fixture reviews use the id prefix `syn-`.
- Timestamps are naive UTC. `Settings.now()` respects `AS_OF` (the fixtures are dated relative to 2026-12-01).
- Current Claude models reject `temperature` and forced `tool_choice`. Use `llm.structured()` (json_schema) for structured output.
- Never send reviewer names to the LLM.
- `data/raw/` holds real scraped reviews. It is git-ignored; never commit it. `data/fixtures/` is synthetic (`ops/make_fixtures.py`).

## Commands
- Unit tests (no secrets): `.venv/Scripts/python -m pytest -q`
- Lint: `.venv/Scripts/python -m ruff check . && .venv/Scripts/python -m ruff format --check .`
- LLM evals: `/eval`, or `python -m evals.run_tagging_eval` plus `pytest evals -v` (needs ANTHROPIC_API_KEY)
- Run: `streamlit run main.py`. Reset the demo data by deleting `local/demo.db`.
- Fetch real reviews: `python ops/fetch_reviews.py --limit 300` (needs OUTSCRAPER_API_KEY)
- Load and tag them: `DATABASE_URL=sqlite:///local/reviews.db python ops/seed.py`
- Refresh chain ratings: `python ops/fetch_chain_ratings.py` (needs OUTSCRAPER_API_KEY)
