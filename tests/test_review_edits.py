import shutil

import pytest
from fastapi.testclient import TestClient

from reviewpulse import analytics
from reviewpulse.api import app
from reviewpulse.db import session_scope
from reviewpulse.devtools import use_database

LAJKONIK = "lajkonik-zablocie"
SPAM = "syn-L14"


@pytest.fixture
def client(seeded_db, tmp_path):
    """The API on a throwaway copy of the seeded DB, so edits don't leak into other tests."""
    copy = tmp_path / "edits.db"
    shutil.copy(seeded_db, copy)
    use_database(f"sqlite:///{copy.as_posix()}")
    yield TestClient(app)
    use_database(f"sqlite:///{seeded_db.as_posix()}")


def row(client, review_id):
    return next(r for r in client.get("/reviews/table").json() if r["review_id"] == review_id)


def inbox_ids():
    with session_scope() as s:
        return {x["review_id"] for x in analytics.inbox(s, LAJKONIK, limit=100)}


def test_labels_are_saved_and_seen_by_analytics(client):
    body = {"sentiment": "mixed", "urgency": "high", "topics": {"cleanliness": "negative"}}
    assert client.patch("/reviews/syn-L02", json=body).status_code == 200
    saved = row(client, "syn-L02")
    assert (saved["sentiment"], saved["urgency"], saved["topics"]) == ("mixed", "high", {"cleanliness": "negative"})
    with session_scope() as s:
        found = analytics.search_reviews(s, LAJKONIK, aspect="cleanliness", limit=25)
    assert "syn-L02" in {r["review_id"] for r in found}


def test_reply_goes_from_draft_to_approved_to_replied(client):
    client.patch("/reviews/syn-L02", json={"reply": "Thank you!"})
    assert (row(client, "syn-L02")["reply_status"], row(client, "syn-L02")["reply"]) == ("draft", "Thank you!")
    assert "syn-L02" in inbox_ids()

    client.patch("/reviews/syn-L02", json={"reply_status": "approved draft"})
    drafts = [d for d in client.get("/drafts").json() if d["review_id"] == "syn-L02"]
    assert [(d["status"], d["final_text"]) for d in drafts] == [("approved", "Thank you!")]

    client.patch("/reviews/syn-L02", json={"reply_status": "replied"})
    assert row(client, "syn-L02")["reply_status"] == "replied"
    assert "syn-L02" not in inbox_ids()


def test_approved_reply_is_no_longer_waiting(client):
    def waiting():
        with session_scope() as s:
            count = analytics.location_stats(s, LAJKONIK, days=30)["open_needs_reply"]
            found = analytics.search_reviews(s, LAJKONIK, needs_reply=True, limit=25)
        return count, "syn-L02" in {r["review_id"] for r in found}

    before, _ = waiting()
    client.patch("/reviews/syn-L02", json={"reply": "Thank you!"})
    assert waiting() == (before, True)  # a draft alone does not count as answered
    client.patch("/reviews/syn-L02", json={"reply_status": "approved draft"})
    assert waiting() == (before - 1, False)


def test_clearing_the_reply_removes_it(client):
    client.patch("/reviews/syn-L02", json={"reply": "Thank you!", "reply_status": "replied"})
    client.patch("/reviews/syn-L02", json={"reply": ""})
    saved = row(client, "syn-L02")
    assert saved["reply"] == "" and saved["reply_status"] == "needs reply"


def test_status_that_needs_text_is_rejected_without_it(client):
    client.patch("/reviews/syn-L02", json={"reply_status": "no reply needed"})
    response = client.patch("/reviews/syn-L02", json={"reply_status": "replied", "urgency": "high"})
    assert response.status_code == 400
    assert row(client, "syn-L02")["urgency"] != "high"  # nothing from the rejected request is kept


def test_suspicious_can_be_cleared_and_set_again(client):
    client.patch(f"/reviews/{SPAM}", json={"suspicious": False})
    assert not row(client, SPAM)["suspicious"]
    assert SPAM not in inbox_ids()

    client.patch(f"/reviews/{SPAM}", json={"suspicious": True})
    assert row(client, SPAM)["suspicious"]
    assert SPAM in inbox_ids()


def test_unknown_review_is_404(client):
    assert client.patch("/reviews/nope", json={"urgency": "low"}).status_code == 404
