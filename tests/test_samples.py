from reviewpulse import analytics
from reviewpulse.db import session_scope
from reviewpulse.samples import add_samples, remove_samples


def _lajkonik(s):
    return next(x for x in analytics.list_locations(s) if x["location_key"] == "lajkonik-zablocie")


def test_add_and_remove_samples(seeded_db):
    with session_scope() as s:
        before = _lajkonik(s)
    try:
        assert add_samples() == 5
        assert add_samples() == 0  # idempotent
        with session_scope() as s:
            loc = _lajkonik(s)
            suspects = {x["review_id"]: x for x in analytics.suspects(s, "lajkonik-zablocie")}
            praise = analytics.praise_reviews(s, "lajkonik-zablocie")
        assert loc["sample_count"] == 5
        assert loc["avg_rating_without_samples"] == before["avg_rating_all_time"]
        assert loc["avg_rating_all_time"] < before["avg_rating_all_time"]
        assert sum(k.startswith("sample-") for k in suspects) == 5  # tag, burst or duplicate flags all of them
        assert any("identical" in x for x in suspects["sample-copy-a"]["signals"])
        assert not any(r["review_id"].startswith("sample-") for r in praise)
    finally:
        assert remove_samples() == 5
    with session_scope() as s:
        assert _lajkonik(s) == before
