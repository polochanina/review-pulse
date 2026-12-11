from reviewpulse.services.agent.report import find_unsupported_numbers

DATA = {
    "target": {"avg_rating": 3.11, "avg_rating_change": -0.75, "review_count": 9, "owner_reply_rate_pct": 33.3},
    "period": {"start": "2026-11-01"},
    "rating_distribution": {"1": 2, "5": 3},
}


def test_grounded_numbers_pass():
    text = "Average rating 3.11 (3.1), down -0.75 over 9 reviews; reply rate 33.3% on 2026-11-01. Top 3 actions."
    assert find_unsupported_numbers(text, DATA) == []


def test_hallucinated_numbers_flagged():
    text = "Rating fell by 18% to 3.11 and 42 guests complained."
    assert find_unsupported_numbers(text, DATA) == ["18", "42"]
