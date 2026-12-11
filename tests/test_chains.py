from reviewpulse.chains import summarize
from reviewpulse.places import load_places


def test_summarize_weights_by_review_count_and_ignores_other_places():
    place = load_places().by_key("knitted-coffee")
    results = [
        {"google_id": place.google_id, "name": "Knitted Coffee", "rating": 5.0, "reviews": 100},
        {"google_id": "b", "name": "KNITTED COFFEE RYNEK", "rating": 4.0, "reviews": 300},
        {"google_id": "b", "name": "KNITTED COFFEE RYNEK", "rating": 4.0, "reviews": 300},  # duplicate
        {"google_id": "c", "name": "Some Other Cafe", "rating": 1.0, "reviews": 999},
    ]
    row = summarize(place.chain, place, results)
    assert row["chain_rating"] == 4.25
    assert row["branches"] == 2 and row["chain_reviews"] == 400
    assert row["location_rating"] == 5.0


def test_summarize_needs_two_branches():
    place = load_places().by_key("knitted-coffee")
    assert summarize(place.chain, place, [{"google_id": "a", "name": "Knitted", "rating": 5, "reviews": 1}]) is None
