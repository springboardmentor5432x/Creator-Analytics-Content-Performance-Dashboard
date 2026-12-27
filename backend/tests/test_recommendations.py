from datetime import date, datetime, timedelta, timezone

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models import (
    ContentMetric,
    ContentPost,
    CreatorProfile,
    SocialAccount,
    User,
)
from app.recommendation_service import (
    best_posting_times,
    build_recommendations,
    growth_strategies,
    topic_suggestions,
)


def _creator_profile(db: Session) -> CreatorProfile:
    user = db.query(User).filter_by(email="demo@creatoriq.dev").one()
    return db.query(CreatorProfile).filter_by(user_id=user.id).one()


def _add_post_with_metric(
    db: Session,
    account: SocialAccount,
    title: str,
    published_at: datetime,
    *,
    views: int,
    likes: int,
    comments: int = 0,
    shares: int = 0,
    saves: int = 0,
    recorded_on: date | None = None,
) -> ContentPost:
    post = ContentPost(
        social_account_id=account.id,
        title=title,
        content_type="Video",
        published_at=published_at,
    )
    db.add(post)
    db.flush()
    db.add(ContentMetric(
        content_post_id=post.id,
        recorded_on=recorded_on or date.today(),
        views=views,
        likes=likes,
        comments=comments,
        shares=shares,
        saves=saves,
        reach=max(views - 10, 0),
        impressions=views,
        engagement_rate=round(
            (likes + comments + shares + saves) / max(views - 10, 1) * 100, 2
        ),
        metrics_available=["views", "likes", "comments", "shares", "saves", "reach", "impressions"],
    ))
    return post


def test_posting_times_ranked_from_post_engagement(test_engine):
    with Session(test_engine) as db:
        profile = _creator_profile(db)
        account = (
            db.query(SocialAccount)
            .filter_by(creator_profile_id=profile.id, platform="YouTube")
            .first()
        )

        base = datetime.now(timezone.utc).replace(
            hour=0, minute=0, second=0, microsecond=0,
        )

        _add_post_with_metric(
            db, account, "Evening deep dive",
            base + timedelta(hours=18),
            views=1000, likes=500,
        )
        _add_post_with_metric(
            db, account, "Morning quick tip",
            base + timedelta(hours=8),
            views=1000, likes=30,
        )
        db.commit()

        result = best_posting_times(db, profile)

    assert result["available"] is True
    assert result["source"] == "post_engagement"
    assert result["slots"], "expected at least one ranked hour"
    assert result["slots"][0]["hour"] == "18:00"
    assert result["slots"][0]["samples"] >= 1
    assert result["slots"][0]["score"] > result["slots"][1]["score"]


def test_topic_suggestions_rank_hashtags_by_engagement(test_engine):
    with Session(test_engine) as db:
        profile = _creator_profile(db)
        account = (
            db.query(SocialAccount)
            .filter_by(creator_profile_id=profile.id, platform="Instagram")
            .first()
        )

        base = datetime.now(timezone.utc).replace(
            hour=12, minute=0, second=0, microsecond=0,
        )

        _add_post_with_metric(
            db, account, "#python tips that work",
            base, views=1000, likes=150,
        )
        _add_post_with_metric(
            db, account, "no tags here",
            base, views=1000, likes=10,
        )
        db.commit()

        result = topic_suggestions(db, profile)

    assert result["available"] is True
    tags = [topic["tag"] for topic in result["topics"]]
    assert "#python" in tags
    top = result["topics"][0]
    assert top["tag"] == "#python"
    assert top["avg_engagement"] > 0
    assert top["samples"] == 1


def test_growth_strategies_are_data_grounded(test_engine):
    with Session(test_engine) as db:
        profile = _creator_profile(db)

        cards = growth_strategies(db, profile)
        payload = build_recommendations(db, profile)

    assert cards, "expected at least one strategy card"
    for card in cards:
        assert set(card) == {"title", "why", "action", "priority"}
        assert card["priority"] in ("high", "medium", "low")

    assert payload["data_coverage"]["connected_accounts"] >= 1
    assert payload["data_coverage"]["posts"] >= 1
    assert payload["posting_times"]["available"] is True
    assert payload["generated_at"]


def test_recommendations_endpoint_role_gated(client: TestClient, creator_token: str):
    response = client.get(
        "/api/recommendations",
        headers={"Authorization": f"Bearer {creator_token}"},
    )

    assert response.status_code == 200, response.text
    data = response.json()

    assert set(data) >= {"posting_times", "topics", "strategies", "data_coverage", "generated_at"}
    assert data["posting_times"]["available"] is True
    assert isinstance(data["strategies"], list)


def test_recommendations_reject_non_creator_roles(client: TestClient, admin_token: str):
    response = client.get(
        "/api/recommendations",
        headers={"Authorization": f"Bearer {admin_token}"},
    )

    assert response.status_code == 403
