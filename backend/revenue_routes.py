import os
from datetime import date
from decimal import Decimal
from typing import Optional, List
from fastapi import APIRouter, Header, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from database import engine
from auth_helper import get_authenticated_user

router = APIRouter(prefix="/api/revenue", tags=["Revenue & Sponsorships"])


class RevenueCreate(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    source: str = Field(min_length=1, max_length=100)
    amount: Decimal = Field(gt=0)
    currency: str = Field(default="INR", min_length=3, max_length=3)
    date: date
    description: Optional[str] = None
    payment_status: str = Field(default="paid", max_length=30)
    campaign_id: Optional[int] = None
    sponsor_name: Optional[str] = None
    creator_id: Optional[int] = None


class RevenueUpdate(BaseModel):
    title: Optional[str] = None
    source: Optional[str] = None
    amount: Optional[Decimal] = None
    currency: Optional[str] = None
    date: Optional[date] = None
    description: Optional[str] = None
    payment_status: Optional[str] = None
    campaign_id: Optional[int] = None
    sponsor_name: Optional[str] = None


class SponsorshipCreate(BaseModel):
    sponsor_name: str = Field(min_length=1, max_length=200)
    sponsorship_name: str = Field(min_length=1, max_length=200)
    agreed_payment: Decimal = Field(default=Decimal("0"), ge=0)
    currency: str = Field(default="INR", min_length=3, max_length=3)
    payment_status: str = Field(default="pending", max_length=30)
    start_date: Optional[date] = None
    end_date: Optional[date] = None
    notes: Optional[str] = None
    campaign_id: Optional[int] = None
    creator_id: Optional[int] = None


class SponsorshipUpdate(BaseModel):
    sponsor_name: Optional[str] = None
    sponsorship_name: Optional[str] = None
    agreed_payment: Optional[Decimal] = None
    currency: Optional[str] = None
    payment_status: Optional[str] = None
    start_date: Optional[date] = None
    end_date: Optional[date] = None
    notes: Optional[str] = None
    campaign_id: Optional[int] = None


def get_creator_id_for_user(connection, user_id: int) -> Optional[int]:
    row = connection.execute(
        text("SELECT creator_id FROM creators WHERE user_id = :user_id"),
        {"user_id": user_id},
    ).mappings().first()
    return row["creator_id"] if row else None


# -------------------- REVENUE CRUD --------------------

@router.get("")
def list_revenue(
    source: Optional[str] = None,
    payment_status: Optional[str] = None,
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    authorization: Optional[str] = Header(default=None),
):
    user = get_authenticated_user(authorization)

    with engine.connect() as connection:
        creator_id = get_creator_id_for_user(connection, user["user_id"])

        conditions = ["1=1"]
        params = {}

        if user["role"] == "creator":
            if not creator_id:
                return {"count": 0, "revenue": []}
            conditions.append("r.creator_id = :creator_id")
            params["creator_id"] = creator_id
        elif user["role"] in ("agency", "marketing_team"):
            conditions.append("""
                (r.campaign_id IN (
                    SELECT c.campaign_id FROM campaigns c
                    LEFT JOIN organization_members om ON om.organization_id = c.organization_id
                    WHERE om.user_id = :user_id OR c.owner_user_id = :user_id
                ) OR :role = 'agency' OR :role = 'marketing_team')
            """)
            params["user_id"] = user["user_id"]
            params["role"] = user["role"]

        if source:
            conditions.append("LOWER(r.source) = LOWER(:source)")
            params["source"] = source
        if payment_status:
            conditions.append("LOWER(r.payment_status) = LOWER(:payment_status)")
            params["payment_status"] = payment_status
        if start_date:
            conditions.append("r.date >= :start_date")
            params["start_date"] = start_date
        if end_date:
            conditions.append("r.date <= :end_date")
            params["end_date"] = end_date

        where_clause = " AND ".join(conditions)

        result = connection.execute(
            text(f"""
                SELECT 
                    r.revenue_id,
                    r.creator_id,
                    c.creator_name,
                    r.title,
                    r.source,
                    r.amount,
                    r.currency,
                    r.payment_status,
                    r.date,
                    r.description,
                    r.sponsor_name,
                    r.campaign_id,
                    camp.campaign_name,
                    r.created_at
                FROM revenue r
                JOIN creators c ON c.creator_id = r.creator_id
                LEFT JOIN campaigns camp ON camp.campaign_id = r.campaign_id
                WHERE {where_clause}
                ORDER BY r.date DESC, r.revenue_id DESC
            """),
            params,
        )

        records = [dict(row) for row in result.mappings().all()]
        return {"count": len(records), "revenue": records}


@router.post("")
def add_revenue(
    revenue: RevenueCreate,
    authorization: Optional[str] = Header(default=None),
):
    user = get_authenticated_user(authorization)

    with engine.begin() as connection:
        creator_id = revenue.creator_id
        if not creator_id:
            creator_id = get_creator_id_for_user(connection, user["user_id"])

        if not creator_id:
            if user.get("role") == "creator":
                c_res = connection.execute(
                    text("INSERT INTO creators (user_id, creator_name) VALUES (:user_id, :name) RETURNING creator_id"),
                    {"user_id": user["user_id"], "name": user.get("name", "Creator")},
                )
                creator_id = c_res.scalar_one()
            else:
                first_c = connection.execute(text("SELECT creator_id FROM creators LIMIT 1")).mappings().first()
                if first_c:
                    creator_id = first_c["creator_id"]
                else:
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail="A valid creator is required to record revenue.",
                    )

        result = connection.execute(
            text("""
                INSERT INTO revenue (
                    creator_id,
                    campaign_id,
                    title,
                    source,
                    amount,
                    currency,
                    payment_status,
                    date,
                    description,
                    sponsor_name
                )
                VALUES (
                    :creator_id,
                    :campaign_id,
                    :title,
                    :source,
                    :amount,
                    :currency,
                    :payment_status,
                    :date,
                    :description,
                    :sponsor_name
                )
                RETURNING
                    revenue_id, creator_id, campaign_id, title, source,
                    amount, currency, payment_status, date, description, sponsor_name, created_at
            """),
            {
                "creator_id": creator_id,
                "campaign_id": revenue.campaign_id,
                "title": revenue.title,
                "source": revenue.source,
                "amount": revenue.amount,
                "currency": revenue.currency,
                "payment_status": revenue.payment_status,
                "date": revenue.date,
                "description": revenue.description,
                "sponsor_name": revenue.sponsor_name,
            },
        )
        record = dict(result.mappings().one())

        # Create alert notification
        msg = f"New revenue recorded: ₹{revenue.amount} from {revenue.source} ({revenue.title})."
        connection.execute(
            text("""
                INSERT INTO notifications (user_id, message, type)
                VALUES (:user_id, :message, 'revenue_alert')
            """),
            {"user_id": user["user_id"], "message": msg},
        )

        return {"message": "Revenue recorded successfully.", "record": record}


@router.patch("/{revenue_id}")
def update_revenue(
    revenue_id: int,
    update: RevenueUpdate,
    authorization: Optional[str] = Header(default=None),
):
    user = get_authenticated_user(authorization)
    changes = update.model_dump(exclude_unset=True)
    if not changes:
        raise HTTPException(status_code=422, detail="Provide at least one field to update.")

    set_clauses = [f"{k} = :{k}" for k in changes.keys()]
    set_sql = ", ".join(set_clauses)

    with engine.begin() as connection:
        result = connection.execute(
            text(f"""
                UPDATE revenue
                SET {set_sql}
                WHERE revenue_id = :revenue_id
                RETURNING *
            """),
            {"revenue_id": revenue_id, **changes},
        )
        row = result.mappings().first()
        if not row:
            raise HTTPException(status_code=404, detail="Revenue record not found.")

        return {"message": "Revenue updated successfully.", "record": dict(row)}


@router.delete("/{revenue_id}")
def delete_revenue(
    revenue_id: int,
    authorization: Optional[str] = Header(default=None),
):
    user = get_authenticated_user(authorization)
    with engine.begin() as connection:
        res = connection.execute(
            text("DELETE FROM revenue WHERE revenue_id = :revenue_id RETURNING revenue_id"),
            {"revenue_id": revenue_id},
        ).first()
        if not res:
            raise HTTPException(status_code=404, detail="Revenue record not found.")

        return {"message": "Revenue record deleted successfully.", "revenue_id": revenue_id}


@router.get("/summary")
def get_revenue_summary(
    authorization: Optional[str] = Header(default=None),
):
    user = get_authenticated_user(authorization)

    with engine.connect() as connection:
        creator_id = get_creator_id_for_user(connection, user["user_id"])

        where_clause = "WHERE 1=1"
        params = {}
        if user["role"] == "creator":
            if not creator_id:
                return {
                    "total_revenue": 0, "paid_revenue": 0, "pending_revenue": 0,
                    "by_source": [], "monthly_trends": [], "campaign_earnings": [], "sponsorship_earnings": 0
                }
            where_clause += " AND r.creator_id = :creator_id"
            params["creator_id"] = creator_id

        # Totals
        totals = connection.execute(
            text(f"""
                SELECT 
                    COALESCE(SUM(amount), 0) AS total_revenue,
                    COALESCE(SUM(CASE WHEN LOWER(payment_status) = 'paid' THEN amount ELSE 0 END), 0) AS paid_revenue,
                    COALESCE(SUM(CASE WHEN LOWER(payment_status) = 'pending' THEN amount ELSE 0 END), 0) AS pending_revenue
                FROM revenue r
                {where_clause}
            """),
            params,
        ).mappings().one()

        # By source
        sources = connection.execute(
            text(f"""
                SELECT 
                    r.source,
                    COALESCE(SUM(amount), 0) AS amount,
                    COUNT(*) AS count
                FROM revenue r
                {where_clause}
                GROUP BY r.source
                ORDER BY amount DESC
            """),
            params,
        ).mappings().all()

        # Monthly trends (last 6-12 months)
        monthly = connection.execute(
            text(f"""
                SELECT 
                    TO_CHAR(r.date, 'Mon YYYY') AS month_label,
                    DATE_TRUNC('month', r.date) AS month_date,
                    COALESCE(SUM(r.amount), 0) AS amount
                FROM revenue r
                {where_clause}
                GROUP BY month_label, month_date
                ORDER BY month_date ASC
            """),
            params,
        ).mappings().all()

        # Campaign-wise earnings
        camp_earnings = connection.execute(
            text(f"""
                SELECT 
                    c.campaign_name,
                    COALESCE(SUM(r.amount), 0) AS amount
                FROM revenue r
                JOIN campaigns c ON c.campaign_id = r.campaign_id
                {where_clause}
                GROUP BY c.campaign_name
                ORDER BY amount DESC
            """),
            params,
        ).mappings().all()

        # Sponsorship earnings
        sponsorship_earnings = connection.execute(
            text(f"""
                SELECT COALESCE(SUM(amount), 0)
                FROM revenue r
                {where_clause} AND LOWER(r.source) LIKE '%sponsor%'
            """),
            params,
        ).scalar_one()

        return {
            "total_revenue": float(totals["total_revenue"]),
            "paid_revenue": float(totals["paid_revenue"]),
            "pending_revenue": float(totals["pending_revenue"]),
            "by_source": [dict(s) for s in sources],
            "monthly_trends": [{"month": m["month_label"], "amount": float(m["amount"])} for m in monthly],
            "campaign_earnings": [dict(c) for c in camp_earnings],
            "sponsorship_earnings": float(sponsorship_earnings),
        }


# -------------------- SPONSORSHIP TRACKING CRUD --------------------

@router.get("/sponsorships")
def list_sponsorships(
    authorization: Optional[str] = Header(default=None),
):
    user = get_authenticated_user(authorization)

    with engine.connect() as connection:
        creator_id = get_creator_id_for_user(connection, user["user_id"])
        where = "1=1"
        params = {}
        if user["role"] == "creator":
            if not creator_id:
                return {"count": 0, "sponsorships": []}
            where = "s.creator_id = :creator_id"
            params["creator_id"] = creator_id

        rows = connection.execute(
            text(f"""
                SELECT 
                    s.sponsorship_id,
                    s.creator_id,
                    c.creator_name,
                    s.campaign_id,
                    camp.campaign_name,
                    s.sponsor_name,
                    s.sponsorship_name,
                    s.agreed_payment,
                    s.currency,
                    s.payment_status,
                    s.start_date,
                    s.end_date,
                    s.notes,
                    s.created_at
                FROM sponsorships s
                JOIN creators c ON c.creator_id = s.creator_id
                LEFT JOIN campaigns camp ON camp.campaign_id = s.campaign_id
                WHERE {where}
                ORDER BY s.created_at DESC, s.sponsorship_id DESC
            """),
            params,
        ).mappings().all()

        return {"count": len(rows), "sponsorships": [dict(r) for r in rows]}


@router.post("/sponsorships")
def create_sponsorship(
    sponsorship: SponsorshipCreate,
    authorization: Optional[str] = Header(default=None),
):
    user = get_authenticated_user(authorization)

    with engine.begin() as connection:
        creator_id = sponsorship.creator_id
        if not creator_id:
            creator_id = get_creator_id_for_user(connection, user["user_id"])
        if not creator_id:
            if user.get("role") == "creator":
                c_res = connection.execute(
                    text("INSERT INTO creators (user_id, creator_name) VALUES (:user_id, :name) RETURNING creator_id"),
                    {"user_id": user["user_id"], "name": user.get("name", "Creator")},
                )
                creator_id = c_res.scalar_one()
            else:
                first_c = connection.execute(text("SELECT creator_id FROM creators LIMIT 1")).mappings().first()
                if first_c:
                    creator_id = first_c["creator_id"]
                else:
                    raise HTTPException(status_code=400, detail="A valid creator is required for sponsorship.")

        res = connection.execute(
            text("""
                INSERT INTO sponsorships (
                    creator_id, campaign_id, sponsor_name, sponsorship_name,
                    agreed_payment, currency, payment_status, start_date, end_date, notes
                )
                VALUES (
                    :creator_id, :campaign_id, :sponsor_name, :sponsorship_name,
                    :agreed_payment, :currency, :payment_status, :start_date, :end_date, :notes
                )
                RETURNING *
            """),
            {
                "creator_id": creator_id,
                "campaign_id": sponsorship.campaign_id,
                "sponsor_name": sponsorship.sponsor_name,
                "sponsorship_name": sponsorship.sponsorship_name,
                "agreed_payment": sponsorship.agreed_payment,
                "currency": sponsorship.currency,
                "payment_status": sponsorship.payment_status,
                "start_date": sponsorship.start_date,
                "end_date": sponsorship.end_date,
                "notes": sponsorship.notes,
            },
        )
        row = dict(res.mappings().one())

        # Also insert or link into revenue record if payment status is paid/pending
        connection.execute(
            text("""
                INSERT INTO revenue (
                    creator_id, campaign_id, sponsorship_id, sponsor_name,
                    title, source, amount, currency, payment_status, date, description
                )
                VALUES (
                    :creator_id, :campaign_id, :sponsorship_id, :sponsor_name,
                    :title, 'Sponsorships', :amount, :currency, :payment_status, CURRENT_DATE, :notes
                )
            """),
            {
                "creator_id": creator_id,
                "campaign_id": sponsorship.campaign_id,
                "sponsorship_id": row["sponsorship_id"],
                "sponsor_name": sponsorship.sponsor_name,
                "title": f"Sponsorship: {sponsorship.sponsorship_name} ({sponsorship.sponsor_name})",
                "amount": sponsorship.agreed_payment,
                "currency": sponsorship.currency,
                "payment_status": sponsorship.payment_status,
                "notes": sponsorship.notes,
            },
        )

        # Notify
        connection.execute(
            text("""
                INSERT INTO notifications (user_id, message, type)
                VALUES (:user_id, :message, 'sponsorship_created')
            """),
            {
                "user_id": user["user_id"],
                "message": f"Sponsorship '{sponsorship.sponsorship_name}' with {sponsorship.sponsor_name} registered (₹{sponsorship.agreed_payment}).",
            },
        )

        return {"message": "Sponsorship created successfully.", "sponsorship": row}


@router.patch("/sponsorships/{sponsorship_id}")
def update_sponsorship(
    sponsorship_id: int,
    update: SponsorshipUpdate,
    authorization: Optional[str] = Header(default=None),
):
    user = get_authenticated_user(authorization)
    changes = update.model_dump(exclude_unset=True)
    if not changes:
        raise HTTPException(status_code=422, detail="Provide at least one field to update.")

    set_clauses = [f"{k} = :{k}" for k in changes.keys()]
    set_sql = ", ".join(set_clauses)

    with engine.begin() as connection:
        result = connection.execute(
            text(f"""
                UPDATE sponsorships
                SET {set_sql}, updated_at = CURRENT_TIMESTAMP
                WHERE sponsorship_id = :sponsorship_id
                RETURNING *
            """),
            {"sponsorship_id": sponsorship_id, **changes},
        )
        row = result.mappings().first()
        if not row:
            raise HTTPException(status_code=404, detail="Sponsorship not found.")

        # Sync revenue payment_status if updated
        if "payment_status" in changes:
            connection.execute(
                text("UPDATE revenue SET payment_status = :status WHERE sponsorship_id = :sponsorship_id"),
                {"status": changes["payment_status"], "sponsorship_id": sponsorship_id},
            )

        return {"message": "Sponsorship updated successfully.", "sponsorship": dict(row)}


@router.delete("/sponsorships/{sponsorship_id}")
def delete_sponsorship(
    sponsorship_id: int,
    authorization: Optional[str] = Header(default=None),
):
    user = get_authenticated_user(authorization)
    with engine.begin() as connection:
        res = connection.execute(
            text("DELETE FROM sponsorships WHERE sponsorship_id = :sponsorship_id RETURNING sponsorship_id"),
            {"sponsorship_id": sponsorship_id},
        ).first()
        if not res:
            raise HTTPException(status_code=404, detail="Sponsorship not found.")

        return {"message": "Sponsorship deleted successfully.", "sponsorship_id": sponsorship_id}

