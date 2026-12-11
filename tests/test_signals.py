from datetime import datetime, timedelta
from types import SimpleNamespace

from reviewpulse.signals import find_signals

NOW = datetime(2026, 12, 1)
RANT = "Okropne miejsce, wszystko nieświeże, obsługa tragiczna. Omijajcie z daleka, nie warto!"


def review(rid, rating, hours_ago, text=None):
    return SimpleNamespace(id=rid, rating=rating, text=text, published_at=NOW - timedelta(hours=hours_ago))


def test_burst_needs_three_low_ratings_within_48_hours():
    two = [review("a", 1, 1), review("b", 2, 10), review("c", 5, 12), review("d", 1, 100)]
    assert find_signals(two) == {}
    three = [*two, review("e", 1, 40)]
    assert set(find_signals(three)) == {"a", "b", "e"}


def test_near_duplicate_text_is_found():
    found = find_signals([review("a", 1, 1, RANT), review("b", 1, 500, RANT + "!!"), review("c", 1, 900, "Za drogo.")])
    assert set(found) == {"a", "b"}


def test_short_or_positive_duplicates_are_ignored():
    assert find_signals([review("a", 1, 1, "Nie polecam"), review("b", 1, 500, "Nie polecam")]) == {}
    assert find_signals([review("a", 5, 1, RANT), review("b", 5, 500, RANT)]) == {}
