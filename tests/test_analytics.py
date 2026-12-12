import pytest

from reviewpulse import analytics
from reviewpulse.config import get_settings
from reviewpulse.db import session_scope
from reviewpulse.services.agent.report import _gather


def test_list_locations(seeded_db):
    with session_scope() as s:
        locs = analytics.list_locations(s)
    assert locs[0]["location_key"] == "lajkonik-zablocie" and locs[0]["is_target"]
    assert {x["location_key"] for x in locs} == {
        "lajkonik-zablocie",
        "kawa-romanowicza",
        "galeria-tortow",
        "knitted-coffee",
    }
    assert next(x for x in locs if x["location_key"] == "lajkonik-zablocie")["reviews_in_db"] == 15


def test_location_stats_last_30_days(seeded_db):
    with session_scope() as s:
        st = analytics.location_stats(s, "lajkonik-zablocie", days=30)
    # L01,L02,L03,L04,L05,L06,L07,L08,L14 are within 30 days
    assert st["review_count"] == 9
    assert st["avg_rating"] == round((5 + 2 + 3 + 1 + 5 + 4 + 5 + 2 + 1) / 9, 2)
    assert st["aspects"]["wait_time"]["negative"] == 3
    assert st["high_urgency_open"] == 1
    assert st["suspicious_count"] == 1
    assert st["previous_period"]["review_count"] == 1  # L09, 45 days ago
    assert sum(v["mentions"] for v in st["previous_period"]["aspects"].values()) > 0


def test_rating_dropped_vs_previous_90(seeded_db):
    with session_scope() as s:
        st = analytics.location_stats(s, "lajkonik-zablocie", days=60)
    assert st["avg_rating_change"] is not None and st["avg_rating_change"] < 0


def test_search_reviews_filters(seeded_db):
    with session_scope() as s:
        res = analytics.search_reviews(s, "lajkonik-zablocie", aspect="wait_time", sentiment="negative")
        assert {r["review_id"] for r in res} == {"syn-L02", "syn-L03", "syn-L08"}
        assert all("author" not in r for r in res)  # never leak reviewer names to the LLM
        open_ = analytics.search_reviews(s, "lajkonik-zablocie", needs_reply=True, limit=25)
        assert "syn-L11" not in {r["review_id"] for r in open_}  # already answered by the owner


def test_compare_locations_aspect(seeded_db):
    with session_scope() as s:
        rows = analytics.compare_locations(s, days=90, aspect="coffee")
    knitted = next(r for r in rows if r["location_key"] == "knitted-coffee")
    assert knitted["coffee"]["mentions"] == 4 and knitted["coffee"]["negative_share_pct"] is not None


def test_bad_inputs_raise_tool_errors(seeded_db):
    with session_scope() as s:
        with pytest.raises(analytics.ToolInputError, match="Valid keys"):
            analytics.location_stats(s, "starbucks")
        with pytest.raises(analytics.ToolInputError, match="Unknown aspect"):
            analytics.search_reviews(s, aspect="vibes")


def test_no_comparison_without_history(seeded_db):
    """Lajkonik's first fixture review is 140 days old: a 90-day window has no full previous period behind it."""
    with session_scope() as s:
        young = analytics.location_stats(s, "lajkonik-zablocie", days=90)
        old = analytics.location_stats(s, "lajkonik-zablocie", days=60)
    assert young["comparison_available"] is False
    assert young["avg_rating_change"] is None and young["previous_period"] is None
    assert old["comparison_available"] is True


def test_brief_compares_with_competitors(seeded_db):
    with session_scope() as s:
        b = analytics.location_brief(s, "kawa-romanowicza", days=90)
        locs = analytics.list_locations(s)
    assert all(x["synthetic"] for x in locs)
    assert b["competitors"]["of"] == 4 and 1 <= b["competitors"]["rank"] <= 4
    assert "kawa-romanowicza" not in {x["location_key"] for x in b["competitors"]["locations"]}
    assert b["competitors"]["avg_rating"] is not None
    assert b["own_chain"] is None  # independent café


def test_brief_flags_wait_time_and_urgent_reply(seeded_db):
    with session_scope() as s:
        b = analytics.location_brief(s, "lajkonik-zablocie", days=30)
    kinds = [a["kind"] for a in b["attention"]]
    assert kinds[:2] == ["suspicious", "urgent"] and "aspect:wait_time" in kinds
    assert b["open_suspects"] == 1


def test_small_samples_count_in_every_figure(seeded_db):
    with session_scope() as s:
        rows = analytics.compare_locations(s, days=30)
        stats = analytics.location_stats(s, "lajkonik-zablocie", days=30)
        brief = analytics.location_brief(s, "lajkonik-zablocie", days=30)
    for r in rows:
        assert (r["avg_rating"] is None) == (r["review_count"] == 0)
    assert all(v["negative_share_pct"] is not None for v in stats["aspects"].values())
    assert stats["avg_rating_change"] is not None  # one review in the previous period is enough
    assert brief["competitors"]["of"] == sum(r["review_count"] > 0 for r in rows)


def test_compare_includes_all_time_google_rating(seeded_db, monkeypatch, tmp_path):
    monkeypatch.setattr(get_settings(), "data_dir", tmp_path)
    (tmp_path / "raw").mkdir()
    (tmp_path / "raw" / "kawa-romanowicza.json").write_text('[{"rating": 4.2, "reviews": 90}]', encoding="utf-8")
    with session_scope() as s:
        rows = {r["location_key"]: r["google_rating"] for r in analytics.compare_locations(s, days=30)}
    assert rows["kawa-romanowicza"] == {"rating": 4.2, "reviews": 90}
    assert rows["knitted-coffee"] is None


def test_report_data_compares_every_competitor_with_reviews(seeded_db):
    with session_scope() as s:
        data = _gather(s, "lajkonik-zablocie", 30)
        rows = analytics.compare_locations(s, days=30)
    expected = {r["location_key"] for r in rows if r["review_count"] and not r["is_target"]}
    assert {c["location_key"] for c in data["competitors"]} == expected
