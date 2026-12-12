import shutil

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from reviewpulse import analytics
from reviewpulse.api import app
from reviewpulse.db import DisputeCase, GeneratedReview, session_scope
from reviewpulse.devtools import use_database
from reviewpulse.generated import add_generated, remove_generated
from reviewpulse.places import load_places

CAFES = [p.key for p in load_places().locations]


@pytest.fixture
def client(seeded_db, tmp_path):
    """The API on a throwaway copy of the seeded DB."""
    copy = tmp_path / "generated.db"
    shutil.copy(seeded_db, copy)
    use_database(f"sqlite:///{copy.as_posix()}")
    yield TestClient(app)
    use_database(f"sqlite:///{seeded_db.as_posix()}")


def app_view() -> dict:
    """Everything the rest of the app reads about reviews."""
    with session_scope() as s:
        return {
            "locations": analytics.list_locations(s),
            "stats": [analytics.location_stats(s, k, 365) for k in CAFES],
            "search": analytics.search_reviews(s, limit=25),
            "table": analytics.review_table(s),
            "suspects": [analytics.suspects(s, k) for k in CAFES],
            "inbox": [analytics.inbox(s, k) for k in CAFES],
            "praise": [analytics.praise_reviews(s, k) for k in CAFES],
        }


def test_every_cafe_gets_five_marked_fakes(client):
    assert add_generated() == 20
    assert add_generated() == 0  # idempotent
    with session_scope() as s:
        rows = list(s.scalars(select(GeneratedReview)))
        for key in CAFES:
            assert len(analytics.generated_reviews(s, key)) == 5
    assert all(r.is_generated and r.is_fake and r.fake_reason for r in rows)
    assert len({r.text for r in rows}) == 20
    assert remove_generated() == 20


def test_generated_reviews_stay_out_of_the_rest_of_the_app(client):
    before = app_view()
    add_generated()
    assert app_view() == before


def test_each_cafe_has_a_copy_pasted_pair(client):
    add_generated()
    with session_scope() as s:
        for key in CAFES:
            copies = [r for r in analytics.generated_reviews(s, key) if any("identical" in x for x in r["signals"])]
            assert len(copies) == 2, key


def test_report_and_dismiss_are_only_recorded(client):
    add_generated()
    first, second = client.get(f"/locations/{CAFES[0]}/generated-reviews").json()[:2]
    assert first["status"] is None

    before = app_view()
    for item, status in ((first, "reported"), (second, "dismissed")):
        r = client.post(f"/generated-reviews/{item['review_id']}/status", json={"status": status})
        assert r.status_code == 200
    saved = {x["review_id"]: x for x in client.get(f"/locations/{CAFES[0]}/generated-reviews").json()}
    assert saved[first["review_id"]]["status"] == "reported" and saved[first["review_id"]]["handled_on"]
    assert saved[second["review_id"]]["status"] == "dismissed"
    assert app_view() == before
    with session_scope() as s:
        assert s.scalar(select(func.count()).select_from(DisputeCase)) == 0

    assert client.post("/generated-reviews/gen-nope/status", json={"status": "reported"}).status_code == 400
    assert remove_generated() == 20
    add_generated()
    assert all(x["status"] is None for x in client.get(f"/locations/{CAFES[0]}/generated-reviews").json())
