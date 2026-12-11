from reviewpulse.services.tagging import tag_review


def test_rating_only_reviews_skip_the_llm():
    res = tag_review(None, 1)
    assert res.model == "rule:rating-only" and res.input_tokens == 0
    assert res.tags.overall_sentiment == "negative" and res.tags.needs_reply
    assert tag_review("   ", 5).tags.overall_sentiment == "positive"
