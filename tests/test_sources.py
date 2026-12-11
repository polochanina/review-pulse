from reviewpulse.services.ingestion.sources import _flatten, normalize


def test_normalize_outscraper_shape():
    raw = [
        [
            {
                "name": "X",
                "reviews_data": [
                    {
                        "review_id": "a",
                        "review_rating": 4,
                        "review_text": "ok",
                        "review_timestamp": 1764590400,
                        "author_title": "Jan K",
                        "owner_answer": "Dzięki",
                        "owner_answer_timestamp": 1764676800,
                    },
                    {
                        "review_id": "b",
                        "review_rating": 5,
                        "review_text": None,
                        "review_datetime_utc": "11/30/2025 10:00:00",
                    },
                    {"review_id": None, "review_rating": 5},  # dropped: no id
                ],
            }
        ]
    ]
    out = normalize(_flatten(raw), "loc")
    assert [r.review_id for r in out] == ["a", "b"]
    assert out[0].owner_reply == "Dzięki" and out[0].published_at.tzinfo is None
    assert out[1].text is None and out[1].published_at.year == 2025
