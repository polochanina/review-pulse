# ReviewPulse: an AI reputation copilot for local businesses

ReviewPulse is a thin vertical slice of an AI-powered review-management platform, built on real Google reviews of a Kraków bakery-café and three competitors in the same neighbourhood (Zabłocie):
- reviews are **ingested** into a local SQLite database;
- an LLM **tags** each one: per-aspect sentiment, urgency, needs-reply and a suspicious flag;
- the owner can **chat with a tool-using agent** about their reputation;
- the app generates **grounded reports** (downloadable as PDF) and drafts **brand-voice replies** for the owner to approve, with instructions the owner can edit per café;
- **suspicious reviews** are surfaced first, and a **dispute assistant** says whether each one breaks Google's policy (and drafts the removal request) or should simply get a reply;
- **social posts** are drafted from real guest praise, with every claim traced to a review;
- a **data page** shows report metrics and every review as filterable tables with CSV export.

LLM integration quality is measured with **evals**.

```
Streamlit UI ──HTTP──► API (FastAPI)
                         ├─ agent routes: LangGraph agent, reports, replies ──► Claude (Anthropic API)
                         │     tools = parameterised analytics, no free SQL
                         └─ /ingest (Outscraper / file) ──► tagger (structured output) ──► SQLite
Langfuse: traces for every LLM call and agent step · deepeval: quality gate in CI
```

| Concern | Choice | Why |
|---|---|---|
| Services | One FastAPI app (ingestion + agent routers) and a Streamlit UI, both started by `main.py` | Keeps an HTTP boundary between UI and backend with a one-command local run |
| LLM | Claude Haiku 5.5 for tagging and replies, Sonnet 5.5 for the agent and reports | Cheap model for high volume, strong model for reasoning |
| Agent | Hand-built LangGraph ReAct graph, 6 typed tools, per-thread memory | Tools are safe, testable functions, so the agent never writes SQL |
| Reports | Fixed workflow: gather → write → **number-grounding check** → rewrite once | Hallucinated metrics are the worst failure in a client report |
| Replies | Human-in-the-loop: draft, edit, approve. The owner edits the voice; safety rules are locked | Nothing is posted automatically, and a custom prompt can't switch off the rules |
| Disputes | Rules detect (bursts, copy-pasted text), an LLM judges against policy, code guardrails check the answer | The costly mistake is reporting a real customer, so doubt means "reply" |
| Social posts | Write → **every claim must quote a real review** → rewrite once | Marketing copy can't invent praise, offers or awards |
| Evals | Classic metrics for tagging; deepeval (ToolCorrectness, GEval, Faithfulness) for the agent, replies and reports | Each component is evaluated in isolation: agent evals run on gold-tagged data |
| Observability | Langfuse (optional, off without keys) | Traces, token cost, prompt iteration |

## Quick start (local)

```bash
python -m pip install -e ".[dev]"
cp .env.example .env              # add ANTHROPIC_API_KEY (and optionally OUTSCRAPER_API_KEY, LANGFUSE_*)
streamlit run main.py             # http://localhost:8501: dashboard, agent chat, reports, reply inbox
```

`main.py` needs no env setup. On first run it creates `local/demo.db` from the synthetic fixtures with gold tags (no LLM), and it starts the API (:8000) in a background thread. The dashboard works without a key. Chat, reports, reply drafts and tagging new reviews need `ANTHROPIC_API_KEY`. Delete `local/demo.db` to reset.

- **Without an Outscraper key**, the demo uses **synthetic** fixtures (`data/fixtures/`, clearly labelled, dated around 2026-12-01). `main.py` sets `AS_OF=2026-12-01` so the "last 30 days" windows line up.
- **With a key**, run `python ops/fetch_reviews.py --limit 300` once to save real reviews to `data/raw/` (git-ignored), then ingest with `source=file`.
- **Fake-review demo:** real data rarely contains obvious fakes, so `python ops/sample_fakes.py` adds five made-up ones (badged "SAMPLE" in the UI, counted in ratings while loaded). `--remove` deletes them.
- **Chain ratings:** three of the four cafés belong to a larger chain. `python ops/fetch_chain_ratings.py` snapshots each chain's current Google rating (review-weighted over its branches; no chain reviews are fetched), and the Overview page shows it next to the café's own rating.

## Evals

```bash
python -m pip install -e ".[dev]"
pytest -q                               # unit tests: no secrets, the LLM is mocked
python -m evals.run_tagging_eval        # tagging: Haiku 5.5 vs Sonnet 5.5, quality / $ / latency
pytest evals -v                         # agent trajectories + groundedness, replies, reports, disputes, posts
```

| Component | Golden data | Metrics |
|---|---|---|
| Tagging | `evals/data/tagging_golden_*.jsonl` (synthetic now; real hand-labelled set next) | aspect P/R/F1 (micro and macro), aspect-sentiment accuracy, overall-sentiment confusion, urgency and needs-reply accuracy, suspicious P/R, cost per 1k reviews, p50 latency |
| Agent | `evals/data/agent_cases.yaml`, 8 cases including out-of-scope | deepeval ToolCorrectness (trajectory), deterministic must-mention facts, GEval groundedness against tool outputs |
| Replies | every gold review that needs a reply | deterministic checks (language match, no surname, contact email on complaints) + GEval brand voice + GEval policy (no compensation promises, no arguing) |
| Reports | 2 locations × periods | deterministic number grounding + deepeval Faithfulness against the source JSON |
| Disputes | `evals/data/dispute_golden.jsonl`, 20 cases: 10 reportable, 10 genuine but harsh | false-positive rate ≤ 10%, recall ≥ 80%, category accuracy ≥ 70%, evidence quotes really in the review ≥ 90% (a smoke gate, not a benchmark) |
| Social posts | 3 generations + 1 adversarial style prompt | every claim quotes a real review; asking for an invented award doesn't produce one |

The judge is **Claude Opus 5.5**, a stronger model than the systems under test, which reduces self-preference bias. Override it with `JUDGE_MODEL`.

<!-- Paste the run_tagging_eval table here after the first run -->

## Repository map

```
src/reviewpulse/
  analytics.py          read-side queries shared by agent tools, reports and dashboard
  api.py                the FastAPI app (mounts the ingestion and agent routers)
  llm.py                model factory, structured output
  prompts/*.md          versioned prompts (tagging, agent system, report, reply, dispute, post)
  prompt_settings.py    per-café editable instructions (rules stay locked)
  signals.py            non-LLM fake-review signals
  pdf.py                report → PDF
  samples.py            made-up fake reviews for the demo
  services/ingestion/   sources (Outscraper, file), pipeline, /ingest routes
  services/tagging.py   tagger (structured output, rating-only shortcut) and tag_pending loop
  services/agent/       LangGraph agent, report workflow, replies, disputes, social posts, routes
  services/ui/          Streamlit (app.py, common.py, views/)
evals/                  golden sets, metrics, deepeval tests, Claude judge
main.py                 Streamlit entry point (also starts the APIs)
_archive/               parked deploy work: Dockerfile, compose, LocalStack, AWS plan, S3/SQS client
```

## Next quarter's features (backlog)

- **AI visibility report:** ask LLMs "best café in Zabłocie for X" on a schedule, and track the brand's mention rate and rank against competitors.
- **SageMaker baseline:** a small multilingual sentiment model on a serverless endpoint, compared with LLM tagging on cost and quality.
- **Fake-review detection** using reviewer history, on top of the current burst and duplicate-text signals.
- **Langfuse datasets and prompt management**, so prompts are versioned in Langfuse and eval runs are linked to them.

## Out of scope (POC)

These are part of a full reputation-management product, left out on purpose to keep this proof of concept focused on the AI features.

| Feature | Why it is out of scope |
|---|---|
| Notifications about new reviews and ranking changes | Needs a scheduler and a delivery service (email, push) running in the background |
| ROI reports | There is no revenue data, so any figure would be made up |
| User roles, permissions and multi-tenancy | The POC has a single local user and no authentication |
| Yext directory submission | Paid third-party integration with no AI component |
| Payments (Authorize.Net) | Nothing is sold in a demo |
| Surveys (SurveyMonkey) | A separate data source that isn't needed to show the review AI |
| Email campaign builder | A separate product area that needs contact lists and consent handling |
| Listing analytics (views, calls, search queries) | Needs the owner's access to the Google Business Profile |
| Social account analytics (age, gender, location) | Needs access to the owner's social accounts |
| Publishing replies and posts to Google, Facebook, Twitter, YouTube | Needs OAuth and app review by each platform; the POC stops at approved drafts |
| Submitting review removal requests automatically | The assistant writes the request and the owner submits it |
| Image and 360° content libraries | Media storage with no AI value for this demo |

*Built with Claude Code: plan mode for the design, then tests-first iterations. See `CLAUDE.md` and `.claude/commands/eval.md`.*
