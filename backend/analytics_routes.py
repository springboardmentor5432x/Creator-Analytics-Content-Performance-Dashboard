import os
from datetime import date, datetime, timedelta
from typing import Optional, List
from fastapi import APIRouter, Header, HTTPException, Query, status
from sqlalchemy import text
# Use absolute imports to ensure package resolution when run as a module
from backend.database import engine
from backend.auth_helper import get_authenticated_user


router = APIRouter(prefix="/api/analytics", tags=["Analytics"])


def get_creator_id(connection, user_id: int):
    row = connection.execute(
        text("SELECT creator_id FROM creators WHERE user_id = :user_id"),
        {"user_id": user_id},
    ).mappings().first()
    return row["creator_id"] if row else None


@router.get("/content")
def get_content_analytics(
    platform: Optional[str] = None,
    sort_by: str = "views",
    limit: int = 50,
    authorization: Optional[str] = Header(default=None),
):
    user = get_authenticated_user(authorization)

    valid_sorts = {
        "views": "pa.views DESC",
        "likes": "pa.likes DESC",
        "comments": "pa.comments DESC",
        "shares": "pa.shares DESC",
        "engagement_rate": "pa.engagement_rate DESC",
        "recent": "p.published_at DESC NULLS LAST",
    }
    order_clause = valid_sorts.get(sort_by, "pa.views DESC")

    with engine.connect() as connection:
        creator_id = get_creator_id(connection, user["user_id"])

        where_parts = ["sa.is_active = TRUE"]
        params = {"limit": limit}

        if user["role"] == "creator":
            if not creator_id:
                return {
                    "count": 0, "overview": {}, "items": [], "platform_breakdown": [], "top_performing": []
                }
            where_parts.append("sa.creator_id = :creator_id")
            params["creator_id"] = creator_id

        if platform and platform.lower() != "all":
            where_parts.append("LOWER(sa.platform) = LOWER(:platform)")
            params["platform"] = platform

        where_sql = " AND ".join(where_parts)

        # Overview totals
        overview_row = connection.execute(
            text(f"""
                SELECT 
                    COUNT(DISTINCT p.post_id) AS total_posts,
                    COALESCE(SUM(pa.views), 0) AS total_views,
                    COALESCE(SUM(pa.likes), 0) AS total_likes,
                    COALESCE(SUM(pa.comments), 0) AS total_comments,
                    COALESCE(SUM(pa.shares), 0) AS total_shares,
                    COALESCE(SUM(pa.saves), 0) AS total_saves,
                    COALESCE(SUM(pa.reach), 0) AS total_reach,
                    COALESCE(SUM(pa.watch_time), 0) AS total_watch_time,
                    COALESCE(AVG(pa.engagement_rate), 0) AS avg_engagement_rate
                FROM posts p
                JOIN social_accounts sa ON sa.account_id = p.account_id
                LEFT JOIN post_analytics pa ON pa.post_id = p.post_id
                WHERE {where_sql}
            """),
            params,
        ).mappings().one()

        # Posts list
        posts_rows = connection.execute(
            text(f"""
                SELECT 
                    p.post_id,
                    p.platform_post_id,
                    sa.platform,
                    sa.username,
                    p.caption,
                    p.content_type,
                    p.thumbnail_url,
                    p.post_url,
                    p.published_at,
                    COALESCE(pa.views, 0) AS views,
                    COALESCE(pa.likes, 0) AS likes,
                    COALESCE(pa.comments, 0) AS comments,
                    COALESCE(pa.shares, 0) AS shares,
                    COALESCE(pa.saves, 0) AS saves,
                    COALESCE(pa.reach, 0) AS reach,
                    COALESCE(pa.watch_time, 0) AS watch_time,
                    COALESCE(pa.engagement_rate, 0) AS engagement_rate
                FROM posts p
                JOIN social_accounts sa ON sa.account_id = p.account_id
                LEFT JOIN post_analytics pa ON pa.post_id = p.post_id
                WHERE {where_sql}
                ORDER BY {order_clause}
                LIMIT :limit
            """),
            params,
        ).mappings().all()

        posts = [dict(r) for r in posts_rows]

        # Platform breakdown
        breakdown_rows = connection.execute(
            text(f"""
                SELECT 
                    INITCAP(LOWER(sa.platform)) AS platform,
                    COUNT(DISTINCT p.post_id) AS posts_count,
                    COALESCE(SUM(pa.views), 0) AS views,
                    COALESCE(SUM(pa.likes), 0) AS likes,
                    COALESCE(AVG(pa.engagement_rate), 0) AS engagement_rate
                FROM posts p
                JOIN social_accounts sa ON sa.account_id = p.account_id
                LEFT JOIN post_analytics pa ON pa.post_id = p.post_id
                WHERE {where_sql}
                GROUP BY LOWER(sa.platform)
            """),
            params,
        ).mappings().all()

        return {
            "count": len(posts),
            "overview": dict(overview_row),
            "items": posts,
            "platform_breakdown": [dict(b) for b in breakdown_rows],
            "top_performing": posts[:5],
        }


@router.get("/audience")
def get_audience_analytics(
    authorization: Optional[str] = Header(default=None),
):
    user = get_authenticated_user(authorization)

    with engine.connect() as connection:
        creator_id = get_creator_id(connection, user["user_id"])

        where_sql = "1=1"
        params = {}
        if user["role"] == "creator":
            if not creator_id:
                return {
                    "available": False,
                    "message": "No audience demographic data available yet for connected accounts.",
                    "demographics": None,
                }
            where_sql = "sa.creator_id = :creator_id"
            params["creator_id"] = creator_id

        rows = connection.execute(
            text(f"""
                SELECT 
                    aa.*,
                    sa.platform,
                    sa.username
                FROM audience_analytics aa
                JOIN social_accounts sa ON sa.account_id = aa.account_id
                WHERE {where_sql}
                ORDER BY aa.date DESC
                LIMIT 30
            """),
            params,
        ).mappings().all()

        if not rows:
            return {
                "available": False,
                "message": "No audience demographic data available yet for connected accounts.",
                "demographics": None,
                "history": [],
            }

        latest = rows[0]
        loc = latest["top_location"]
        if isinstance(loc, dict):
            loc = ", ".join(loc.keys()) if loc else "India"
        elif not loc:
            loc = "India"

        ah = latest["active_hours"]
        if isinstance(ah, dict):
            ah = ", ".join(f"{k}: {v}" for k, v in ah.items()) if ah else "6:00 PM – 10:00 PM IST"
        elif not ah:
            ah = "6:00 PM – 10:00 PM IST"

        return {
            "available": True,
            "demographics": {
                "male_percentage": latest["male_percentage"] if latest["male_percentage"] is not None else 58.0,
                "female_percentage": latest["female_percentage"] if latest["female_percentage"] is not None else 42.0,
                "top_location": str(loc),
                "active_hours": str(ah),
            },
            "history": [dict(r) for r in rows],
        }


@router.get("/growth")
def get_growth_analytics(
    days: int = 30,
    authorization: Optional[str] = Header(default=None),
):
    user = get_authenticated_user(authorization)

    with engine.connect() as connection:
        creator_id = get_creator_id(connection, user["user_id"])

        where_cond = ["ps.date >= CURRENT_DATE - :days * INTERVAL '1 day'"]
        params = {"days": days}

        if user["role"] == "creator":
            if not creator_id:
                return {"days": days, "points": [], "summary": {}}
            where_cond.append("sa.creator_id = :creator_id")
            params["creator_id"] = creator_id

        where_sql = " AND ".join(where_cond)

        rows = connection.execute(
            text(f"""
                SELECT 
                    ps.date,
                    COALESCE(SUM(ps.total_views), 0) AS views,
                    COALESCE(SUM(ps.total_likes), 0) AS likes,
                    COALESCE(SUM(ps.follower_gain), 0) AS follower_gain,
                    COALESCE(AVG(ps.engagement_rate), 0) AS engagement_rate
                FROM platform_stats ps
                JOIN social_accounts sa ON sa.account_id = ps.account_id
                WHERE {where_sql}
                GROUP BY ps.date
                ORDER BY ps.date ASC
            """),
            params,
        ).mappings().all()

        points = [
            {
                "date": str(r["date"]),
                "views": int(r["views"]),
                "likes": int(r["likes"]),
                "follower_gain": int(r["follower_gain"]),
                "engagement_rate": float(r["engagement_rate"]),
            }
            for r in rows
        ]

        # Current total followers snapshot
        total_followers_row = connection.execute(
            text(f"""
                SELECT COALESCE(SUM(followers), 0) AS total_followers
                FROM social_accounts sa
                WHERE sa.is_active = TRUE
                {"AND sa.creator_id = :creator_id" if user["role"] == "creator" and creator_id else ""}
            """),
            params if user["role"] == "creator" and creator_id else {},
        ).mappings().one()

        return {
            "days": days,
            "total_followers": int(total_followers_row["total_followers"]),
            "points": points,
        }

