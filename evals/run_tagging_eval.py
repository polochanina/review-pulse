"""Compare tagging models on the golden set: quality (F1/accuracy) vs cost vs latency.

    python -m evals.run_tagging_eval                                   # Haiku 5.5 vs Sonnet 5.5
    python -m evals.run_tagging_eval --models claude-haiku-5-5 --golden evals/data/tagging_golden_real.jsonl

Writes evals/results/tagging_<timestamp>.json and prints a markdown table for the README.
"""

from __future__ import annotations

import argparse
import json
import statistics
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

from evals.tagging_metrics import pred_from_tags, tagging_metrics
from reviewpulse.config import ROOT
from reviewpulse.devtools import GOLDEN, load_golden
from reviewpulse.services.tagging import tag_review

# USD per 1M tokens (input, output), first-party Anthropic API list prices.
PRICES = {
    "claude-haiku-5-5": (0.10, 0.50),
    "claude-sonnet-5-5": (2.00, 10.00),
    "claude-opus-5-5": (4.00, 20.00),
}


def cost_usd(model: str, input_tokens: int, output_tokens: int) -> float:
    pin, pout = PRICES.get(model, (0.0, 0.0))
    return (input_tokens * pin + output_tokens * pout) / 1_000_000


def run_model(model: str, golden: list[dict], workers: int = 6) -> dict:
    def one(g):
        try:
            return g, tag_review(g["text"], g["rating"], model=model, review_id=g["review_id"]), None
        except Exception as e:  # count as a failure, keep going
            return g, None, repr(e)

    with ThreadPoolExecutor(workers) as ex:
        results = list(ex.map(one, golden))

    pairs, errors, latencies, tin, tout, mistakes = [], [], [], 0, 0, []
    for g, res, err in results:
        if err:
            errors.append({"review_id": g["review_id"], "error": err})
            continue
        pred = pred_from_tags(res.tags)
        pairs.append((g["gold"], pred))
        if res.input_tokens:
            latencies.append(res.latency_s)
        tin, tout = tin + res.input_tokens, tout + res.output_tokens
        if pred != g["gold"]:
            mistakes.append({"review_id": g["review_id"], "text": g["text"], "gold": g["gold"], "pred": pred})
    llm_calls = max(len(latencies), 1)
    return {
        "model": model,
        "metrics": tagging_metrics(pairs) if pairs else None,
        "errors": errors,
        "latency_p50_s": statistics.median(latencies) if latencies else None,
        "latency_p95_s": sorted(latencies)[int(0.95 * (len(latencies) - 1))] if latencies else None,
        "tokens": {"input": tin, "output": tout},
        "cost_per_1k_reviews_usd": round(cost_usd(model, tin, tout) / llm_calls * 1000, 3),
        "mistakes": mistakes,
    }


def _fmt(x, pct=True):
    return "–" if x is None else (f"{100 * x:.0f}%" if pct else f"{x:.2f}")


def table(runs: list[dict]) -> str:
    head = (
        "| model | aspect F1 (micro) | aspect sentiment acc | overall sentiment acc | needs_reply acc | "
        "urgency acc | p50 latency s | $ / 1k reviews | errors |\n|" + "---|" * 9
    )
    rows = []
    for r in runs:
        m = r["metrics"] or {}
        rows.append(
            f"| {r['model']} | {_fmt(m.get('aspect_detection_micro', {}).get('f1'))} "
            f"| {_fmt(m.get('aspect_sentiment_accuracy'))} | {_fmt(m.get('overall_sentiment_accuracy'))} "
            f"| {_fmt(m.get('needs_reply_accuracy'))} | {_fmt(m.get('urgency_accuracy'))} "
            f"| {_fmt(r['latency_p50_s'], pct=False)} | {r['cost_per_1k_reviews_usd']} | {len(r['errors'])} |"
        )
    return "\n".join([head, *rows])


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--models", nargs="+", default=["claude-haiku-5-5", "claude-sonnet-5-5"])
    ap.add_argument("--golden", type=Path, default=GOLDEN)
    args = ap.parse_args()

    golden = load_golden(args.golden)
    runs = [run_model(m, golden) for m in args.models]
    out = ROOT / "evals" / "results" / f"tagging_{datetime.now():%Y%m%dT%H%M%S}.json"
    out.write_text(json.dumps({"golden": str(args.golden), "runs": runs}, indent=1, ensure_ascii=False), "utf-8")
    print(f"\nGolden set: {args.golden.name} ({len(golden)} reviews)\n")
    print(table(runs))
    for r in runs:
        print(f"\n{r['model']}: {len(r['mistakes'])} reviews with at least one wrong label (details in {out.name})")


if __name__ == "__main__":
    main()
