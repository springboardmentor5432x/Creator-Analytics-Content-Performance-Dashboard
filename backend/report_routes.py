import io
import json
import os
from datetime import date, datetime
from typing import Optional
from fastapi import APIRouter, Header, HTTPException, Query, Response, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import text
from database import engine
from auth_helper import get_authenticated_user

from reportlab.lib.pagesizes import letter
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib import colors

import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side

router = APIRouter(prefix="/api/reports", tags=["Reports & Export"])


class ReportGenerateRequest(BaseModel):
    report_type: str = Field(description="content, audience, revenue, growth, or campaigns")
    title: Optional[str] = None
    start_date: Optional[date] = None
    end_date: Optional[date] = None


@router.get("")
def list_reports(
    authorization: Optional[str] = Header(default=None),
):
    user = get_authenticated_user(authorization)

    with engine.connect() as connection:
        if user["role"] == "admin":
            rows = connection.execute(
                text("""
                    SELECT 
                        r.report_id, r.user_id, r.creator_id, r.title,
                        r.report_type, r.file_format, r.file_path, r.summary,
                        r.generated_at, r.created_at, u.name as generated_by
                    FROM reports r
                    LEFT JOIN users u ON u.user_id = r.user_id
                    ORDER BY r.generated_at DESC
                """)
            ).mappings().all()
        else:
            rows = connection.execute(
                text("""
                    SELECT 
                        r.report_id, r.user_id, r.creator_id, r.title,
                        r.report_type, r.file_format, r.file_path, r.summary,
                        r.generated_at, r.created_at, u.name as generated_by
                    FROM reports r
                    LEFT JOIN users u ON u.user_id = r.user_id
                    WHERE r.user_id = :user_id 
                       OR r.creator_id IN (SELECT creator_id FROM creators WHERE user_id = :user_id)
                    ORDER BY r.generated_at DESC
                """),
                {"user_id": user["user_id"]},
            ).mappings().all()

        reports = []
        for r in rows:
            rep = dict(r)
            if isinstance(rep.get("summary"), str):
                try:
                    rep["summary"] = json.loads(rep["summary"])
                except Exception:
                    pass
            reports.append(rep)

        return {"count": len(reports), "reports": reports}


@router.post("/generate")
def generate_report(
    req: ReportGenerateRequest,
    authorization: Optional[str] = Header(default=None),
):
    user = get_authenticated_user(authorization)
    rep_type = req.report_type.lower()
    valid_types = {"content", "audience", "revenue", "growth", "campaigns"}
    if rep_type not in valid_types:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid report type. Allowed types: {', '.join(valid_types)}",
        )

    title = req.title or f"{rep_type.capitalize()} Analytics Report"

    with engine.begin() as connection:
        creator_id = connection.execute(
            text("SELECT creator_id FROM creators WHERE user_id = :user_id"),
            {"user_id": user["user_id"]},
        ).scalar()

        summary_data = {}

        if rep_type == "content":
            # Real content metrics
            totals = connection.execute(text("""
                SELECT 
                    COUNT(DISTINCT p.post_id) as total_posts,
                    COALESCE(SUM(pa.views), 0) as total_views,
                    COALESCE(SUM(pa.likes), 0) as total_likes,
                    COALESCE(AVG(pa.engagement_rate), 0) as avg_engagement
                FROM posts p
                JOIN social_accounts sa ON sa.account_id = p.account_id
                LEFT JOIN post_analytics pa ON pa.post_id = p.post_id
                WHERE sa.is_active = TRUE
            """)).mappings().one()
            summary_data = {
                "total_posts": int(totals["total_posts"]),
                "total_views": int(totals["total_views"]),
                "total_likes": int(totals["total_likes"]),
                "avg_engagement_rate": round(float(totals["avg_engagement"]), 2),
            }

        elif rep_type == "revenue":
            totals = connection.execute(text("""
                SELECT 
                    COALESCE(SUM(amount), 0) as total_revenue,
                    COALESCE(SUM(CASE WHEN LOWER(payment_status) = 'paid' THEN amount ELSE 0 END), 0) as paid_revenue,
                    COALESCE(SUM(CASE WHEN LOWER(payment_status) = 'pending' THEN amount ELSE 0 END), 0) as pending_revenue,
                    COUNT(*) as total_transactions
                FROM revenue
            """)).mappings().one()
            summary_data = {
                "total_revenue": float(totals["total_revenue"]),
                "paid_revenue": float(totals["paid_revenue"]),
                "pending_revenue": float(totals["pending_revenue"]),
                "total_transactions": int(totals["total_transactions"]),
            }

        elif rep_type == "campaigns":
            totals = connection.execute(text("""
                SELECT 
                    COUNT(*) as total_campaigns,
                    COALESCE(SUM(total_budget), 0) as total_budget,
                    COUNT(DISTINCT owner_user_id) as organizations_involved
                FROM campaigns
            """)).mappings().one()
            assigned = connection.execute(text("SELECT COUNT(*) FROM campaign_creators")).scalar() or 0
            summary_data = {
                "total_campaigns": int(totals["total_campaigns"]),
                "total_budget": float(totals["total_budget"]),
                "creators_assigned": int(assigned),
            }

        elif rep_type == "growth":
            totals = connection.execute(text("""
                SELECT 
                    COALESCE(SUM(followers), 0) as total_followers,
                    COUNT(*) as total_connected_accounts
                FROM social_accounts WHERE is_active = TRUE
            """)).mappings().one()
            summary_data = {
                "total_followers": int(totals["total_followers"]),
                "connected_accounts": int(totals["total_connected_accounts"]),
            }

        elif rep_type == "audience":
            aud = connection.execute(text("SELECT COUNT(*) FROM audience_analytics")).scalar() or 0
            summary_data = {
                "audience_data_records": int(aud),
                "status": "Available" if aud > 0 else "Pending platform metrics",
            }

        # Insert into reports table
        res = connection.execute(
            text("""
                INSERT INTO reports (
                    user_id, creator_id, title, report_type, file_path, file_format, summary, generated_at
                )
                VALUES (
                    :user_id, :creator_id, :title, :report_type, :file_path, 'PDF / Excel', :summary, CURRENT_TIMESTAMP
                )
                RETURNING report_id, title, report_type, file_format, generated_at, summary
            """),
            {
                "user_id": user["user_id"],
                "creator_id": creator_id,
                "title": title,
                "report_type": rep_type,
                "file_path": f"/api/reports/export",
                "summary": json.dumps(summary_data),
            },
        )
        row = dict(res.mappings().one())

        # Create notification for user
        connection.execute(
            text("""
                INSERT INTO notifications (user_id, message, type)
                VALUES (:user_id, :message, 'report_generated')
            """),
            {
                "user_id": user["user_id"],
                "message": f"Report '{title}' generated successfully.",
            },
        )

        row["summary"] = summary_data
        return {"message": "Report generated successfully.", "report": row}


# -------------------- PDF EXPORT --------------------

@router.get("/{report_id}/export/pdf")
def export_report_pdf(
    report_id: int,
    authorization: Optional[str] = Header(default=None),
):
    user = get_authenticated_user(authorization)

    with engine.connect() as connection:
        report = connection.execute(
            text("SELECT * FROM reports WHERE report_id = :report_id"),
            {"report_id": report_id},
        ).mappings().first()

        if not report:
            raise HTTPException(status_code=404, detail="Report not found.")

        # Gather real data based on report type
        rep_type = report["report_type"]
        title = report["title"] or f"{rep_type.capitalize()} Report"

        buffer = io.BytesIO()
        doc = SimpleDocTemplate(buffer, pagesize=letter, rightMargin=36, leftMargin=36, topMargin=36, bottomMargin=36)
        elements = []
        styles = getSampleStyleSheet()

        # Styles
        title_style = ParagraphStyle(
            'TitleStyle',
            parent=styles['Heading1'],
            fontSize=22,
            textColor=colors.HexColor('#064e3b'),
            spaceAfter=12,
        )
        subtitle_style = ParagraphStyle(
            'SubtitleStyle',
            parent=styles['Normal'],
            fontSize=10,
            textColor=colors.HexColor('#475569'),
            spaceAfter=18,
        )

        elements.append(Paragraph(f"CreatorIQ — {title}", title_style))
        elements.append(Paragraph(f"Generated: {datetime.now().strftime('%d %b %Y %H:%M')} | User: {user['name']} ({user['role']})", subtitle_style))
        elements.append(Spacer(1, 10))

        # Build table based on type
        data_table = []
        if rep_type == "content":
            data_table.append(["Caption / Title", "Platform", "Views", "Likes", "Engagement"])
            rows = connection.execute(text("""
                SELECT p.caption, sa.platform, COALESCE(pa.views,0) as views, COALESCE(pa.likes,0) as likes, COALESCE(pa.engagement_rate,0) as er
                FROM posts p
                JOIN social_accounts sa ON sa.account_id = p.account_id
                LEFT JOIN post_analytics pa ON pa.post_id = p.post_id
                ORDER BY pa.views DESC LIMIT 20
            """)).mappings().all()
            for r in rows:
                data_table.append([
                    (r["caption"] or "Untitled")[:30],
                    r["platform"],
                    f"{r['views']:,}",
                    f"{r['likes']:,}",
                    f"{r['er']:.1f}%",
                ])

        elif rep_type == "revenue":
            data_table.append(["Title", "Source", "Amount (INR)", "Status", "Date"])
            rows = connection.execute(text("""
                SELECT title, source, amount, payment_status, date
                FROM revenue
                ORDER BY date DESC LIMIT 25
            """)).mappings().all()
            for r in rows:
                data_table.append([
                    (r["title"] or "")[:28],
                    r["source"],
                    f"Rs. {r['amount']:,.2f}",
                    r["payment_status"],
                    str(r["date"]),
                ])

        elif rep_type == "campaigns":
            data_table.append(["Campaign Name", "Client", "Budget", "Status", "Dates"])
            rows = connection.execute(text("""
                SELECT campaign_name, client_name, total_budget, status, start_date, end_date
                FROM campaigns
                ORDER BY created_at DESC LIMIT 20
            """)).mappings().all()
            for r in rows:
                data_table.append([
                    r["campaign_name"][:25],
                    r["client_name"] or "—",
                    f"Rs. {r['total_budget']:,.0f}",
                    r["status"],
                    f"{r['start_date'] or '—'} to {r['end_date'] or '—'}",
                ])

        else: # growth / audience
            data_table.append(["Platform", "Username", "Followers", "Status", "Connected Since"])
            rows = connection.execute(text("""
                SELECT platform, username, followers, is_active, connected_at
                FROM social_accounts
                ORDER BY followers DESC
            """)).mappings().all()
            for r in rows:
                data_table.append([
                    r["platform"],
                    r["username"] or "—",
                    f"{r['followers']:,}",
                    "Active" if r["is_active"] else "Inactive",
                    str(r["connected_at"])[:10],
                ])

        if len(data_table) == 1:
            data_table.append(["No records available in database yet.", "", "", "", ""])

        t = Table(data_table, repeatRows=1)
        t.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#064e3b')),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, 0), 10),
            ('BOTTOMPADDING', (0, 0), (-1, 0), 8),
            ('TOPPADDING', (0, 0), (-1, 0), 8),
            ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.HexColor('#f8fafc'), colors.white]),
            ('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#cbd5e1')),
            ('FONTSIZE', (0, 1), (-1, -1), 9),
            ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ]))
        elements.append(t)

        doc.build(elements)
        buffer.seek(0)

        filename = f"{rep_type}_report_{report_id}.pdf"
        return StreamingResponse(
            buffer,
            media_type="application/pdf",
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )


# -------------------- EXCEL EXPORT --------------------

@router.get("/{report_id}/export/excel")
def export_report_excel(
    report_id: int,
    authorization: Optional[str] = Header(default=None),
):
    user = get_authenticated_user(authorization)

    with engine.connect() as connection:
        report = connection.execute(
            text("SELECT * FROM reports WHERE report_id = :report_id"),
            {"report_id": report_id},
        ).mappings().first()

        if not report:
            raise HTTPException(status_code=404, detail="Report not found.")

        rep_type = report["report_type"]
        title = report["title"] or f"{rep_type.capitalize()} Report"

        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = rep_type.capitalize()

        # Title styling
        ws.append([f"CreatorIQ — {title}"])
        ws.append([f"Generated on {datetime.now().strftime('%Y-%m-%d %H:%M:%S')} by {user['name']}"])
        ws.append([]) # Blank row

        header_fill = PatternFill(start_color="064E3B", end_color="064E3B", fill_type="solid")
        header_font = Font(name="Calibri", size=11, bold=True, color="FFFFFF")

        if rep_type == "content":
            headers = ["Post ID", "Caption", "Platform", "Views", "Likes", "Comments", "Shares", "Engagement Rate (%)"]
            ws.append(headers)
            rows = connection.execute(text("""
                SELECT p.post_id, p.caption, sa.platform, 
                       COALESCE(pa.views,0) as views, COALESCE(pa.likes,0) as likes, 
                       COALESCE(pa.comments,0) as comments, COALESCE(pa.shares,0) as shares, 
                       COALESCE(pa.engagement_rate,0) as er
                FROM posts p
                JOIN social_accounts sa ON sa.account_id = p.account_id
                LEFT JOIN post_analytics pa ON pa.post_id = p.post_id
                ORDER BY pa.views DESC
            """)).mappings().all()
            for r in rows:
                ws.append([r["post_id"], r["caption"] or "Untitled", r["platform"], r["views"], r["likes"], r["comments"], r["shares"], r["er"]])

        elif rep_type == "revenue":
            headers = ["Revenue ID", "Title", "Source", "Amount", "Currency", "Status", "Date", "Sponsor"]
            ws.append(headers)
            rows = connection.execute(text("""
                SELECT revenue_id, title, source, amount, currency, payment_status, date, sponsor_name
                FROM revenue
                ORDER BY date DESC
            """)).mappings().all()
            for r in rows:
                ws.append([r["revenue_id"], r["title"], r["source"], float(r["amount"]), r["currency"], r["payment_status"], str(r["date"]), r["sponsor_name"] or ""])

        elif rep_type == "campaigns":
            headers = ["Campaign ID", "Campaign Name", "Client", "Total Budget", "Currency", "Status", "Start Date", "End Date"]
            ws.append(headers)
            rows = connection.execute(text("""
                SELECT campaign_id, campaign_name, client_name, total_budget, currency, status, start_date, end_date
                FROM campaigns
                ORDER BY created_at DESC
            """)).mappings().all()
            for r in rows:
                ws.append([r["campaign_id"], r["campaign_name"], r["client_name"] or "", float(r["total_budget"]), r["currency"], r["status"], str(r["start_date"] or ""), str(r["end_date"] or "")])

        else: # growth / audience
            headers = ["Account ID", "Platform", "Username", "Followers", "Active", "Connected At"]
            ws.append(headers)
            rows = connection.execute(text("""
                SELECT account_id, platform, username, followers, is_active, connected_at
                FROM social_accounts
                ORDER BY followers DESC
            """)).mappings().all()
            for r in rows:
                ws.append([r["account_id"], r["platform"], r["username"] or "", r["followers"], "Yes" if r["is_active"] else "No", str(r["connected_at"])])

        # Style header row (row 4)
        for col in range(1, len(ws[4]) + 1):
            cell = ws.cell(row=4, column=col)
            cell.fill = header_fill
            cell.font = header_font
            cell.alignment = Alignment(horizontal="center")

        # Auto-adjust column widths
        for col in ws.columns:
            max_len = max(len(str(cell.value or '')) for cell in col)
            col_letter = openpyxl.utils.get_column_letter(col[0].column)
            ws.column_dimensions[col_letter].width = max(max_len + 3, 12)

        buffer = io.BytesIO()
        wb.save(buffer)
        buffer.seek(0)

        filename = f"{rep_type}_report_{report_id}.xlsx"
        return StreamingResponse(
            buffer,
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )

