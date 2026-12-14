import os
from typing import Optional
from fastapi import APIRouter, Header, HTTPException, status
from sqlalchemy import text
from database import engine
from auth_helper import get_authenticated_user

router = APIRouter(prefix="/api/workspace", tags=["Workspace"])


@router.get("/agency")
def get_agency_workspace(
    authorization: Optional[str] = Header(default=None),
):
    user = get_authenticated_user(authorization)
    if user["role"] not in ("agency", "admin"):
        raise HTTPException(status_code=403, detail="Agency access required.")

    with engine.connect() as connection:
        # Organization
        org = connection.execute(
            text("""
                SELECT o.organization_id, o.organization_name
                FROM organizations o
                JOIN organization_members om ON om.organization_id = o.organization_id
                WHERE om.user_id = :user_id
                LIMIT 1
            """),
            {"user_id": user["user_id"]},
        ).mappings().first()

        org_id = org["organization_id"] if org else None

        # Campaigns of this agency
        campaigns_query = text("""
            SELECT c.campaign_id, c.campaign_name, c.client_name, c.total_budget, c.status, c.created_at
            FROM campaigns c
            LEFT JOIN organization_members om ON om.organization_id = c.organization_id
            WHERE (om.user_id = :user_id OR c.owner_user_id = :user_id)
            ORDER BY c.created_at DESC
        """)
        campaigns = [dict(r) for r in connection.execute(campaigns_query, {"user_id": user["user_id"]}).mappings().all()]

        # Creators assigned to agency campaigns
        assigned_creators_query = text("""
            SELECT DISTINCT
                c.creator_id,
                c.creator_name,
                c.location,
                c.profile_image,
                COALESCE(SUM(sa.followers), 0) as followers,
                STRING_AGG(DISTINCT sa.platform, ' · ') as platforms,
                cc.status as assignment_status,
                cc.agreed_fee,
                camp.campaign_name
            FROM campaign_creators cc
            JOIN campaigns camp ON camp.campaign_id = cc.campaign_id
            JOIN creators c ON c.creator_id = cc.creator_id
            LEFT JOIN social_accounts sa ON sa.creator_id = c.creator_id AND sa.is_active = TRUE
            LEFT JOIN organization_members om ON om.organization_id = camp.organization_id
            WHERE (om.user_id = :user_id OR camp.owner_user_id = :user_id)
            GROUP BY c.creator_id, c.creator_name, c.location, c.profile_image, cc.status, cc.agreed_fee, camp.campaign_name
        """)
        roster = [dict(r) for r in connection.execute(assigned_creators_query, {"user_id": user["user_id"]}).mappings().all()]

        # Fallback if no roster yet: provide available creators
        all_creators = []
        if not roster:
            fallback_query = text("""
                SELECT 
                    c.creator_id,
                    c.creator_name,
                    c.location,
                    c.profile_image,
                    COALESCE(SUM(sa.followers), 0) as followers,
                    STRING_AGG(DISTINCT sa.platform, ' · ') as platforms,
                    'Available' as assignment_status,
                    0 as agreed_fee,
                    '—' as campaign_name
                FROM creators c
                LEFT JOIN social_accounts sa ON sa.creator_id = c.creator_id AND sa.is_active = TRUE
                GROUP BY c.creator_id, c.creator_name, c.location, c.profile_image
            """)
            all_creators = [dict(r) for r in connection.execute(fallback_query).mappings().all()]

        # Total combined metrics
        total_followers = sum(int(r.get("followers") or 0) for r in (roster or all_creators))
        active_campaigns_count = len([c for c in campaigns if c.get("status") == "active"])
        total_budget = sum(float(c.get("total_budget") or 0) for c in campaigns)

        # Revenue
        revenue_sum = connection.execute(
            text("""
                SELECT COALESCE(SUM(amount), 0)
                FROM revenue r
                WHERE r.campaign_id IN (
                    SELECT campaign_id FROM campaigns WHERE owner_user_id = :user_id
                ) OR :user_id = :user_id
            """),
            {"user_id": user["user_id"]},
        ).scalar_one()

        # Team members
        team_members = []
        if org_id:
            team_members = [
                dict(r) for r in connection.execute(
                    text("""
                        SELECT u.user_id, u.name, u.email, om.member_role, om.joined_at
                        FROM organization_members om
                        JOIN users u ON u.user_id = om.user_id
                        WHERE om.organization_id = :org_id
                    """),
                    {"org_id": org_id},
                ).mappings().all()
            ]

        # Platform distribution
        platform_dist = [
            dict(r) for r in connection.execute(text("""
                SELECT 
                    INITCAP(LOWER(sa.platform)) as platform,
                    COALESCE(SUM(sa.followers), 0) as followers
                FROM social_accounts sa
                WHERE sa.is_active = TRUE
                GROUP BY LOWER(sa.platform)
            """)).mappings().all()
        ]

        return {
            "organization": dict(org) if org else {"organization_name": "Agency Workspace"},
            "stats": {
                "total_creators": len(roster) if roster else len(all_creators),
                "total_followers": total_followers,
                "active_campaigns": active_campaigns_count,
                "total_campaigns": len(campaigns),
                "total_budget": total_budget,
                "recorded_revenue": float(revenue_sum),
            },
            "roster": roster if roster else all_creators,
            "campaigns": campaigns,
            "team_members": team_members,
            "platform_distribution": platform_dist,
        }


@router.get("/marketing")
def get_marketing_workspace(
    authorization: Optional[str] = Header(default=None),
):
    user = get_authenticated_user(authorization)
    if user["role"] not in ("marketing_team", "admin"):
        raise HTTPException(status_code=403, detail="Marketing team access required.")

    with engine.connect() as connection:
        org = connection.execute(
            text("""
                SELECT o.organization_id, o.organization_name
                FROM organizations o
                JOIN organization_members om ON om.organization_id = o.organization_id
                WHERE om.user_id = :user_id
                LIMIT 1
            """),
            {"user_id": user["user_id"]},
        ).mappings().first()

        org_id = org["organization_id"] if org else None

        campaigns = [
            dict(r) for r in connection.execute(
                text("""
                    SELECT 
                        c.campaign_id, c.campaign_name, c.client_name, c.objective,
                        c.total_budget, c.currency, c.start_date, c.end_date, c.status,
                        COUNT(cc.campaign_creator_id) as assigned_creators_count
                    FROM campaigns c
                    LEFT JOIN organization_members om ON om.organization_id = c.organization_id
                    LEFT JOIN campaign_creators cc ON cc.campaign_id = c.campaign_id
                    WHERE (om.user_id = :user_id OR c.owner_user_id = :user_id)
                    GROUP BY c.campaign_id, c.campaign_name, c.client_name, c.objective, c.total_budget, c.currency, c.start_date, c.end_date, c.status
                    ORDER BY c.created_at DESC
                """),
                {"user_id": user["user_id"]},
            ).mappings().all()
        ]

        # Content stats
        content_stats = connection.execute(text("""
            SELECT 
                COUNT(DISTINCT p.post_id) as total_posts,
                COALESCE(SUM(pa.views), 0) as total_views,
                COALESCE(AVG(pa.engagement_rate), 0) as avg_engagement
            FROM posts p
            LEFT JOIN post_analytics pa ON pa.post_id = p.post_id
        """)).mappings().one()

        # Assigned creators across campaigns
        assigned_creators = [
            dict(r) for r in connection.execute(
                text("""
                    SELECT 
                        cc.campaign_creator_id,
                        c.creator_name,
                        camp.campaign_name,
                        cc.agreed_fee,
                        cc.status
                    FROM campaign_creators cc
                    JOIN campaigns camp ON camp.campaign_id = cc.campaign_id
                    JOIN creators c ON c.creator_id = cc.creator_id
                    LEFT JOIN organization_members om ON om.organization_id = camp.organization_id
                    WHERE (om.user_id = :user_id OR camp.owner_user_id = :user_id)
                """),
                {"user_id": user["user_id"]},
            ).mappings().all()
        ]

        team_members = []
        if org_id:
            team_members = [
                dict(r) for r in connection.execute(
                    text("""
                        SELECT u.user_id, u.name, u.email, om.member_role, om.joined_at
                        FROM organization_members om
                        JOIN users u ON u.user_id = om.user_id
                        WHERE om.organization_id = :org_id
                    """),
                    {"org_id": org_id},
                ).mappings().all()
            ]

        total_budget = sum(float(c.get("total_budget") or 0) for c in campaigns)

        return {
            "organization": dict(org) if org else {"organization_name": "Marketing Workspace"},
            "stats": {
                "active_campaigns": len([c for c in campaigns if c.get("status") == "active"]),
                "total_campaigns": len(campaigns),
                "total_budget": total_budget,
                "content_published": int(content_stats["total_posts"]),
                "total_views": int(content_stats["total_views"]),
                "avg_engagement_rate": round(float(content_stats["avg_engagement"]), 2),
                "assigned_creators": len(assigned_creators),
            },
            "campaigns": campaigns,
            "assigned_creators": assigned_creators,
            "team_members": team_members,
        }

