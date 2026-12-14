import os
from datetime import date
from decimal import Decimal
from typing import Optional

from fastapi import APIRouter, Header, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from database import engine
from auth_helper import get_authenticated_user

router = APIRouter(prefix="/api/campaigns", tags=["Campaigns"])


class CampaignCreate(BaseModel):
    campaign_name: str = Field(min_length=1, max_length=200)
    client_name: Optional[str] = Field(default=None, max_length=200)
    description: Optional[str] = None
    objective: Optional[str] = Field(default=None, max_length=100)
    total_budget: Decimal = Field(default=Decimal("0"), ge=0)
    currency: str = Field(default="INR", min_length=3, max_length=3)
    start_date: Optional[date] = None
    end_date: Optional[date] = None


class CampaignCreatorAssign(BaseModel):
    creator_id: int = Field(gt=0)
    agreed_fee: Decimal = Field(default=Decimal("0"), ge=0)
    notes: Optional[str] = None


class CampaignCreatorUpdate(BaseModel):
    agreed_fee: Optional[Decimal] = Field(default=None, ge=0)
    status: Optional[str] = None
    notes: Optional[str] = None


def check_campaign_access(connection, campaign_id: int, user: dict):
    if user["role"] == "admin":
        return connection.execute(
            text("""
                SELECT campaign_id, campaign_name, owner_user_id, organization_id, status, total_budget
                FROM campaigns
                WHERE campaign_id = :campaign_id
            """),
            {"campaign_id": campaign_id},
        ).mappings().first()

    return connection.execute(
        text("""
            SELECT c.campaign_id, c.campaign_name, c.owner_user_id, c.organization_id, c.status, c.total_budget
            FROM campaigns c
            LEFT JOIN organization_members om ON om.organization_id = c.organization_id
            WHERE c.campaign_id = :campaign_id
              AND (c.owner_user_id = :user_id OR om.user_id = :user_id)
        """),
        {"campaign_id": campaign_id, "user_id": user["user_id"]},
    ).mappings().first()


@router.get("/creators/available")
def list_available_creators(
    authorization: Optional[str] = Header(default=None),
):
    user = get_authenticated_user(authorization)
    with engine.connect() as connection:
        rows = connection.execute(text("""
            SELECT 
                c.creator_id,
                c.user_id,
                c.creator_name,
                c.bio,
                c.profile_image,
                c.location,
                COALESCE(SUM(sa.followers), 0) AS followers,
                COUNT(DISTINCT sa.account_id) AS accounts_count,
                COALESCE(STRING_AGG(DISTINCT sa.platform, ', '), 'Unconnected') AS platforms
            FROM creators c
            LEFT JOIN social_accounts sa ON sa.creator_id = c.creator_id AND sa.is_active = TRUE
            GROUP BY c.creator_id, c.user_id, c.creator_name, c.bio, c.profile_image, c.location
            ORDER BY c.creator_name ASC
        """)).mappings().all()

        return {"count": len(rows), "creators": [dict(r) for r in rows]}


@router.post("")
def create_campaign(
    campaign: CampaignCreate,
    authorization: Optional[str] = Header(default=None),
):
    user = get_authenticated_user(authorization)

    if user["role"] not in ("marketing_team", "agency", "admin"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Your role cannot create campaigns.",
        )

    if (
        campaign.start_date
        and campaign.end_date
        and campaign.end_date < campaign.start_date
    ):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="end_date must be on or after start_date.",
        )

    try:
        with engine.begin() as connection:
            # Check or create organization for the user
            org = connection.execute(
                text("""
                    SELECT om.organization_id
                    FROM organization_members om
                    WHERE om.user_id = :user_id
                    LIMIT 1
                """),
                {"user_id": user["user_id"]},
            ).mappings().first()

            if not org:
                org_type = "agency" if user["role"] == "agency" else "marketing_team"
                org_res = connection.execute(
                    text("""
                        INSERT INTO organizations (organization_name, organization_type, created_by)
                        VALUES (:name, :type, :user_id)
                        RETURNING organization_id
                    """),
                    {
                        "name": f"{user['name']}'s Workspace",
                        "type": org_type,
                        "user_id": user["user_id"],
                    },
                )
                organization_id = org_res.scalar_one()
                connection.execute(
                    text("""
                        INSERT INTO organization_members (organization_id, user_id, member_role)
                        VALUES (:org_id, :user_id, 'owner')
                    """),
                    {"org_id": organization_id, "user_id": user["user_id"]},
                )
            else:
                organization_id = org["organization_id"]

            result = connection.execute(
                text("""
                    INSERT INTO campaigns (
                        owner_user_id,
                        organization_id,
                        campaign_name,
                        client_name,
                        description,
                        objective,
                        total_budget,
                        currency,
                        start_date,
                        end_date,
                        status
                    )
                    VALUES (
                        :owner_user_id,
                        :organization_id,
                        :campaign_name,
                        :client_name,
                        :description,
                        :objective,
                        :total_budget,
                        :currency,
                        :start_date,
                        :end_date,
                        'active'
                    )
                    RETURNING
                        campaign_id,
                        owner_user_id,
                        organization_id,
                        campaign_name,
                        client_name,
                        description,
                        objective,
                        total_budget,
                        currency,
                        start_date,
                        end_date,
                        status,
                        created_at
                """),
                {
                    "owner_user_id": user["user_id"],
                    "organization_id": organization_id,
                    **campaign.model_dump(),
                },
            )
            created = dict(result.mappings().one())

            # Notify user
            connection.execute(
                text("""
                    INSERT INTO notifications (user_id, message, type)
                    VALUES (:user_id, :message, 'campaign_created')
                """),
                {
                    "user_id": user["user_id"],
                    "message": f"Campaign '{created['campaign_name']}' created successfully.",
                },
            )

        return {
            "message": "Campaign created successfully.",
            "campaign": created,
        }

    except HTTPException:
        raise
    except SQLAlchemyError:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Could not create the campaign.",
        )


@router.get("")
def list_campaigns(
    authorization: Optional[str] = Header(default=None),
):
    user = get_authenticated_user(authorization)

    try:
        with engine.connect() as connection:
            if user["role"] == "admin":
                result = connection.execute(
                    text("""
                        SELECT
                            c.campaign_id,
                            c.owner_user_id,
                            c.organization_id,
                            c.campaign_name,
                            c.client_name,
                            c.description,
                            c.objective,
                            c.total_budget,
                            c.currency,
                            c.start_date,
                            c.end_date,
                            c.status,
                            c.created_at,
                            c.updated_at
                        FROM campaigns c
                        ORDER BY c.created_at DESC, c.campaign_id DESC
                    """)
                )
            elif user["role"] == "creator":
                result = connection.execute(
                    text("""
                        SELECT DISTINCT
                            c.campaign_id,
                            c.owner_user_id,
                            c.organization_id,
                            c.campaign_name,
                            c.client_name,
                            c.description,
                            c.objective,
                            c.total_budget,
                            c.currency,
                            c.start_date,
                            c.end_date,
                            c.status,
                            c.created_at,
                            c.updated_at
                        FROM campaigns c
                        JOIN campaign_creators cc ON cc.campaign_id = c.campaign_id
                        JOIN creators cr ON cr.creator_id = cc.creator_id
                        WHERE cr.user_id = :user_id
                        ORDER BY c.created_at DESC, c.campaign_id DESC
                    """),
                    {"user_id": user["user_id"]},
                )
            else:
                result = connection.execute(
                    text("""
                        SELECT DISTINCT
                            c.campaign_id,
                            c.owner_user_id,
                            c.organization_id,
                            c.campaign_name,
                            c.client_name,
                            c.description,
                            c.objective,
                            c.total_budget,
                            c.currency,
                            c.start_date,
                            c.end_date,
                            c.status,
                            c.created_at,
                            c.updated_at
                        FROM campaigns c
                        LEFT JOIN organization_members om
                            ON om.organization_id = c.organization_id
                        WHERE om.user_id = :user_id OR c.owner_user_id = :user_id
                        ORDER BY c.created_at DESC, c.campaign_id DESC
                    """),
                    {"user_id": user["user_id"]},
                )

            rows = result.mappings().all()
            campaigns = [dict(row) for row in rows]

        return {"count": len(campaigns), "campaigns": campaigns}

    except SQLAlchemyError:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Could not retrieve campaigns.",
        )


@router.post("/{campaign_id}/creators")
def assign_creator_to_campaign(
    campaign_id: int,
    assignment: CampaignCreatorAssign,
    authorization: Optional[str] = Header(default=None),
):
    user = get_authenticated_user(authorization)

    if user["role"] not in ("marketing_team", "agency", "admin"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Your role cannot assign creators to campaigns.",
        )

    try:
        with engine.begin() as connection:
            campaign = check_campaign_access(connection, campaign_id, user)
            if not campaign:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Campaign not found.",
                )

            creator = connection.execute(
                text("""
                    SELECT creator_id, user_id, creator_name
                    FROM creators
                    WHERE creator_id = :creator_id
                """),
                {"creator_id": assignment.creator_id},
            ).mappings().first()

            if not creator:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Creator not found.",
                )

            result = connection.execute(
                text("""
                    INSERT INTO campaign_creators (
                        campaign_id,
                        creator_id,
                        agreed_fee,
                        notes,
                        status
                    )
                    VALUES (
                        :campaign_id,
                        :creator_id,
                        :agreed_fee,
                        :notes,
                        'active'
                    )
                    RETURNING
                        campaign_creator_id,
                        campaign_id,
                        creator_id,
                        assigned_at,
                        status,
                        agreed_fee,
                        notes
                """),
                {
                    "campaign_id": campaign_id,
                    "creator_id": assignment.creator_id,
                    "agreed_fee": assignment.agreed_fee,
                    "notes": assignment.notes,
                },
            )
            assigned = dict(result.mappings().one())

            # Notify the assigned creator
            if creator["user_id"]:
                connection.execute(
                    text("""
                        INSERT INTO notifications (user_id, message, type)
                        VALUES (:user_id, :message, 'campaign_assignment')
                    """),
                    {
                        "user_id": creator["user_id"],
                        "message": f"You were assigned to campaign '{campaign['campaign_name']}' with fee ₹{assignment.agreed_fee}.",
                    },
                )

        return {
            "message": "Creator assigned to campaign successfully.",
            "assignment": assigned,
        }

    except HTTPException:
        raise
    except SQLAlchemyError as exc:
        if getattr(getattr(exc, "orig", None), "sqlstate", None) == "23505":
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="This creator is already assigned to the campaign.",
            )
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Could not assign creator to campaign.",
        )


@router.get("/{campaign_id}/creators")
def list_campaign_creators(
    campaign_id: int,
    authorization: Optional[str] = Header(default=None),
):
    user = get_authenticated_user(authorization)

    if user["role"] not in ("marketing_team", "agency", "admin", "creator"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Your role cannot view campaign creators.",
        )

    try:
        with engine.connect() as connection:
            if user["role"] != "creator":
                campaign = check_campaign_access(connection, campaign_id, user)
                if not campaign:
                    raise HTTPException(
                        status_code=status.HTTP_404_NOT_FOUND,
                        detail="Campaign not found.",
                    )

            result = connection.execute(
                text("""
                    SELECT
                        cc.campaign_creator_id,
                        cc.campaign_id,
                        cc.creator_id,
                        c.creator_name,
                        c.profile_image,
                        cc.assigned_at,
                        cc.status,
                        cc.agreed_fee,
                        cc.notes
                    FROM campaign_creators cc
                    JOIN creators c
                      ON c.creator_id = cc.creator_id
                    WHERE cc.campaign_id = :campaign_id
                    ORDER BY cc.assigned_at DESC
                """),
                {"campaign_id": campaign_id},
            )

            creators = [dict(row) for row in result.mappings().all()]

        return {
            "campaign_id": campaign_id,
            "count": len(creators),
            "creators": creators,
        }

    except HTTPException:
        raise
    except SQLAlchemyError:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Could not retrieve campaign creators.",
        )


@router.patch("/{campaign_id}/creators/{creator_id}")
def update_campaign_creator(
    campaign_id: int,
    creator_id: int,
    update: CampaignCreatorUpdate,
    authorization: Optional[str] = Header(default=None),
):
    user = get_authenticated_user(authorization)

    if user["role"] not in ("marketing_team", "agency", "admin"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Your role cannot update campaign creators.",
        )

    allowed_statuses = {
        "invited", "accepted", "declined",
        "active", "completed", "removed",
    }

    changes = update.model_dump(exclude_unset=True)
    if not changes:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Provide at least one field to update.",
        )

    if "status" in changes and changes["status"] not in allowed_statuses:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Invalid creator assignment status.",
        )

    try:
        with engine.begin() as connection:
            campaign = check_campaign_access(connection, campaign_id, user)
            if not campaign:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Campaign not found.",
                )

            result = connection.execute(
                text("""
                    UPDATE campaign_creators
                    SET agreed_fee = COALESCE(:agreed_fee, agreed_fee),
                        status = COALESCE(:status, status),
                        notes = CASE WHEN :notes_provided THEN :notes ELSE notes END
                    WHERE campaign_id = :campaign_id
                      AND creator_id = :creator_id
                    RETURNING
                        campaign_creator_id,
                        campaign_id,
                        creator_id,
                        assigned_at,
                        status,
                        agreed_fee,
                        notes
                """),
                {
                    "campaign_id": campaign_id,
                    "creator_id": creator_id,
                    "agreed_fee": changes.get("agreed_fee"),
                    "status": changes.get("status"),
                    "notes_provided": "notes" in changes,
                    "notes": changes.get("notes"),
                },
            )

            updated_row = result.mappings().first()
            if not updated_row:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Creator assignment not found.",
                )

        return {
            "message": "Creator assignment updated successfully.",
            "assignment": dict(updated_row),
        }

    except HTTPException:
        raise
    except SQLAlchemyError:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Could not update creator assignment.",
        )


@router.delete("/{campaign_id}/creators/{creator_id}")
def remove_campaign_creator(
    campaign_id: int,
    creator_id: int,
    authorization: Optional[str] = Header(default=None),
):
    user = get_authenticated_user(authorization)

    if user["role"] not in ("marketing_team", "agency", "admin"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Your role cannot remove campaign creators.",
        )

    try:
        with engine.begin() as connection:
            campaign = check_campaign_access(connection, campaign_id, user)
            if not campaign:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Campaign not found.",
                )

            result = connection.execute(
                text("""
                    DELETE FROM campaign_creators
                    WHERE campaign_id = :campaign_id
                      AND creator_id = :creator_id
                    RETURNING campaign_creator_id
                """),
                {
                    "campaign_id": campaign_id,
                    "creator_id": creator_id,
                },
            ).first()

            if not result:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Creator assignment not found.",
                )

        return {
            "message": "Creator removed from campaign successfully.",
            "campaign_id": campaign_id,
            "creator_id": creator_id,
        }

    except HTTPException:
        raise
    except SQLAlchemyError:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Could not remove creator from campaign.",
        )
