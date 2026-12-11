"""Classic classification metrics for the tagging step (no LLM judge needed: we have gold labels).

- aspect detection: per-aspect precision / recall / F1 on "is this aspect mentioned", plus micro and macro F1
- aspect sentiment accuracy: on aspects both gold and prediction found
- overall sentiment / urgency / needs_reply accuracy, suspicious precision & recall
"""

from __future__ import annotations

from collections import Counter

from reviewpulse.models import Aspect

ASPECTS = [a.value for a in Aspect]


def _prf(tp: int, fp: int, fn: int) -> dict:
    p = tp / (tp + fp) if tp + fp else None
    r = tp / (tp + fn) if tp + fn else None
    f = 2 * p * r / (p + r) if p and r else (0.0 if (p is not None and r is not None) else None)
    return {"precision": p, "recall": r, "f1": f, "support": tp + fn}


def tagging_metrics(pairs: list[tuple[dict, dict]]) -> dict:
    """pairs = [(gold, pred)], each {'overall_sentiment', 'aspects': {aspect: sentiment}, 'needs_reply',
    'urgency', 'suspicious'}."""
    counts = {a: Counter() for a in ASPECTS}
    sent_ok = sent_n = 0
    acc = Counter()
    susp = Counter()
    confusion: Counter = Counter()
    for gold, pred in pairs:
        ga, pa = gold["aspects"], pred["aspects"]
        for a in ASPECTS:
            if a in ga and a in pa:
                counts[a]["tp"] += 1
                sent_n += 1
                sent_ok += ga[a] == pa[a]
            elif a in pa:
                counts[a]["fp"] += 1
            elif a in ga:
                counts[a]["fn"] += 1
        for k in ("overall_sentiment", "needs_reply", "urgency"):
            acc[k] += gold[k] == pred[k]
        confusion[(gold["overall_sentiment"], pred["overall_sentiment"])] += 1
        g, p = gold["suspicious"], pred["suspicious"]
        susp["tp" if g and p else "fp" if p else "fn" if g else "tn"] += 1

    per_aspect = {a: _prf(c["tp"], c["fp"], c["fn"]) for a, c in counts.items()}
    tot = sum((c for c in counts.values()), Counter())
    f1s = [m["f1"] for m in per_aspect.values() if m["f1"] is not None]
    n = len(pairs)
    return {
        "n": n,
        "aspect_detection_micro": _prf(tot["tp"], tot["fp"], tot["fn"]),
        "aspect_detection_macro_f1": sum(f1s) / len(f1s) if f1s else None,
        "per_aspect": per_aspect,
        "aspect_sentiment_accuracy": sent_ok / sent_n if sent_n else None,
        "overall_sentiment_accuracy": acc["overall_sentiment"] / n,
        "needs_reply_accuracy": acc["needs_reply"] / n,
        "urgency_accuracy": acc["urgency"] / n,
        "suspicious": _prf(susp["tp"], susp["fp"], susp["fn"]),
        "sentiment_confusion": {f"{g}->{p}": c for (g, p), c in sorted(confusion.items())},
    }


def pred_from_tags(tags) -> dict:
    """ReviewTags -> the comparable dict shape (first mention per aspect wins, like the worker)."""
    aspects: dict[str, str] = {}
    for a in tags.aspects:
        aspects.setdefault(a.aspect.value, a.sentiment.value)
    return {
        "overall_sentiment": tags.overall_sentiment.value,
        "aspects": aspects,
        "needs_reply": tags.needs_reply,
        "urgency": tags.urgency.value,
        "suspicious": tags.suspicious,
    }
