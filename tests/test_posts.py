from reviewpulse.models import PostClaim, PostDraft
from reviewpulse.services.agent import posts

REVIEWS = [{"review_id": "r1", "rating": 5, "text": "Chleb na zakwasie zawsze świeży."}]


def draft(text="Fresh sourdough every day.", review_id="r1", quote="zawsze świeży"):
    return PostDraft(text=text, claims=[PostClaim(claim="Bread is fresh", review_id=review_id, quote=quote)])


def test_traceable_post_passes():
    assert posts.check_post(draft(), REVIEWS) == []


def test_invented_sources_and_numbers_fail():
    assert posts.check_post(draft(quote="best in Kraków"), REVIEWS)
    assert posts.check_post(draft(review_id="r99"), REVIEWS)
    assert posts.check_post(PostDraft(text="We are great.", claims=[]), REVIEWS)
    assert "40" in posts.check_post(draft(text="Fresh bread, 40% off!"), REVIEWS)[0]


def test_failed_check_triggers_one_rewrite(monkeypatch):
    drafts = iter([draft(quote="made up"), draft()])
    seen = []

    def fake_write(reviews, location_key, platform, style, model=None, feedback=None):
        seen.append(feedback)
        return next(drafts)

    monkeypatch.setattr(posts, "write_post", fake_write)
    _, issues = posts.generate_post(REVIEWS, "lajkonik-zablocie", "google")
    assert issues == [] and seen[0] is None and seen[1] is not None
