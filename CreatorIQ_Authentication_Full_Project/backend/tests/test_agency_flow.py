import pytest
import asyncio
import uuid
from httpx import AsyncClient, ASGITransport
from app.main import app
from app.database import engine
from sqlalchemy import text


@pytest.mark.asyncio
async def test_all_12_requirements():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        test_id = str(uuid.uuid4())[:8]
        agency_email = f"agency_{test_id}@testagency.com"
        agency_password = "TestAgencyPass123!"

        print("=== TEST 1: Register new agency user ===")
        reg_res = await client.post(
            "/api/auth/register",
            json={
                "full_name": "Alpha Stellar Agency",
                "email": agency_email,
                "password": agency_password,
                "role": "agency",
            },
        )
        assert reg_res.status_code == 201, f"Registration failed: {reg_res.text}"
        user_data = reg_res.json()
        assert user_data["email"] == agency_email
        assert user_data["role"] == "agency"
        print("[PASS] TEST 1 PASSED: Agency registered:", agency_email)

        print("=== TEST 2 & 3: Login & Load Agency Dashboard without 404s ===")
        login_res = await client.post(
            "/api/auth/login",
            data={
                "username": agency_email,
                "password": agency_password,
            },
        )
        assert login_res.status_code == 200, f"Login failed: {login_res.text}"
        token = login_res.json()["access_token"]
        headers = {"Authorization": f"Bearer {token}"}

        # Check all agency endpoints load with 200
        ov_res = await client.get("/api/agency/overview", headers=headers)
        assert ov_res.status_code == 200, f"Overview returned {ov_res.status_code}"
        ov = ov_res.json()
        assert ov["total_clients"] == 0
        assert ov["active_creators"] == 0
        assert ov["total_campaigns"] == 0
        assert ov["total_audience_reach"] is None
        print("[PASS] TEST 2 & 3 PASSED: Logged in, Overview loaded cleanly without fake data.")

        print("=== TEST 4 & 5: Add, Edit, Delete Client in PostgreSQL ===")
        # Add client
        cl_create = await client.post(
            "/api/agency/clients",
            headers=headers,
            json={
                "name": "Nordic Outdoor Gear",
                "email": f"contact_{test_id}@nordic.com",
                "phone": "+45 1234 5678",
                "company": "Nordic Apparel ApS",
                "status": "Active",
                "website": "https://nordicgear.com",
                "social_accounts": "@nordicoutdoor on IG",
                "notes": "Fall 2026 campaign sponsor",
            },
        )
        assert cl_create.status_code == 201, cl_create.text
        client_id = cl_create.json()["id"]
        assert cl_create.json()["name"] == "Nordic Outdoor Gear"

        # Verify client in PostgreSQL directly
        with engine.connect() as conn:
            pg_row = conn.execute(
                text("SELECT name, email, company FROM agency_clients WHERE id = :id"),
                {"id": client_id},
            ).fetchone()
            assert pg_row is not None and pg_row[0] == "Nordic Outdoor Gear"
        print("[PASS] Client verified in PostgreSQL:", pg_row[0])

        # Edit client
        cl_edit = await client.put(
            f"/api/agency/clients/{client_id}",
            headers=headers,
            json={
                "company": "Nordic Outdoor International",
                "status": "Onboarding",
            },
        )
        assert cl_edit.status_code == 200, cl_edit.text
        assert cl_edit.json()["company"] == "Nordic Outdoor International"
        assert cl_edit.json()["status"] == "Onboarding"
        print("[PASS] Client updated in PostgreSQL")

        # Add second client so we can test delete on one while keeping one for campaigns
        cl_temp = await client.post(
            "/api/agency/clients",
            headers=headers,
            json={
                "name": "Temp Client",
                "email": f"temp_{test_id}@temp.com",
            },
        )
        temp_id = cl_temp.json()["id"]
        del_res = await client.delete(f"/api/agency/clients/{temp_id}", headers=headers)
        assert del_res.status_code == 200
        # Verify deleted in PG
        with engine.connect() as conn:
            del_check = conn.execute(
                text("SELECT count(*) FROM agency_clients WHERE id = :id"),
                {"id": temp_id},
            ).scalar()
            assert del_check == 0
        print("[PASS] TEST 4 & 5 PASSED: Client CRUD and PG persistence verified.")

        print("=== TEST 6: Add or Invite Creator ===")
        # We add the real registered creator (user 1: user@example.com with 31M subs YouTube connection)
        cr_res = await client.post(
            "/api/agency/creators",
            headers=headers,
            json={
                "creator_name": "Village Cooking Channel",
                "creator_email": "user@example.com",
                "platform": "YouTube",
                "status": "Active",
                "notes": "Leading regional culinary channel",
            },
        )
        assert cr_res.status_code == 201, cr_res.text
        cr_data = cr_res.json()
        assert cr_data["has_connected_account"] is True
        assert cr_data["subscriber_count"] == 31000000
        print(
            f"[PASS] TEST 6 PASSED: Creator added with live channel: {cr_data['channel_title']} (Subs: {cr_data['subscriber_count']})"
        )

        # Connect creator to client
        conn_res = await client.post(
            f"/api/agency/clients/{client_id}/creators",
            headers=headers,
            json={"creator_id": 1},
        )
        assert conn_res.status_code == 201

        print("=== TEST 7 & 8: Create Campaign and Assign Creators ===")
        camp_create = await client.post(
            "/api/agency/campaigns",
            headers=headers,
            json={
                "name": "Nordic Winter Expedition 2026",
                "client_id": client_id,
                "description": "Showcase insulated outerwear during outdoor cooking expeditions.",
                "status": "Active",
                "budget": 120000,
                "currency": "USD",
                "start_date": "2026-11-01",
                "end_date": "2026-12-15",
                "target_views": 1000000,
                "target_engagement_rate": 2.5,
                "creator_ids": [1],
            },
        )
        assert camp_create.status_code == 201, camp_create.text
        camp_id = camp_create.json()["id"]
        assert camp_create.json()["actual_views"] > 0
        assert camp_create.json()["client_name"] == "Nordic Outdoor Gear"
        print(
            "[PASS] TEST 7 & 8 PASSED: Campaign saved in PostgreSQL with assigned creator. Actual views:",
            camp_create.json()["actual_views"],
        )

        print("=== TEST 9: Analytics update with real data ===")
        an_res = await client.get("/api/agency/analytics?range=30d", headers=headers)
        assert an_res.status_code == 200
        an = an_res.json()
        assert an["total_views"] > 0
        assert an["total_reach"] == 31000000
        assert len(an["top_content"]) > 0
        print(
            f"[PASS] TEST 9 PASSED: Analytics updated dynamically: Total Views: {an['total_views']}, Reach: {an['total_reach']}, Top Videos: {len(an['top_content'])}"
        )

        print("=== TEST 10: Generate and export reports ===")
        rep_res = await client.get("/api/agency/reports?report_type=all", headers=headers)
        assert rep_res.status_code == 200
        assert len(rep_res.json()["rows"]) > 0

        exp_res = await client.get("/api/agency/reports/export?report_type=all", headers=headers)
        assert exp_res.status_code == 200
        assert (
            'attachment; filename="agency_report_all'
            in exp_res.headers.get("content-disposition", "")
        )
        assert "Nordic Winter Expedition 2026" in exp_res.text
        print("[PASS] TEST 10 PASSED: Dynamic reports generated and CSV exported.")

        print("=== TEST 11: Multi-agency data isolation ===")
        # Register Agency 2
        agency2_email = f"agency2_{test_id}@testagency.com"
        reg2 = await client.post(
            "/api/auth/register",
            json={
                "full_name": "Beta Partner Agency",
                "email": agency2_email,
                "password": "TestAgencyPass123!",
                "role": "agency",
            },
        )
        assert reg2.status_code == 201
        login2 = await client.post(
            "/api/auth/login",
            data={"username": agency2_email, "password": "TestAgencyPass123!"},
        )
        token2 = login2.json()["access_token"]
        headers2 = {"Authorization": f"Bearer {token2}"}

        # Agency 2 checks clients and campaigns
        a2_clients = await client.get("/api/agency/clients", headers=headers2)
        assert len(a2_clients.json()) == 0, "Agency 2 saw clients from Agency 1!"
        a2_camps = await client.get("/api/agency/campaigns", headers=headers2)
        assert len(a2_camps.json()) == 0, "Agency 2 saw campaigns from Agency 1!"

        # Agency 2 attempts to fetch Agency 1's client and campaign
        a2_try_client = await client.get(
            f"/api/agency/clients/{client_id}", headers=headers2
        )
        assert (
            a2_try_client.status_code == 404
        ), "Data leak! Agency 2 could access Agency 1 client!"
        a2_try_camp = await client.get(
            f"/api/agency/campaigns/{camp_id}", headers=headers2
        )
        assert (
            a2_try_camp.status_code == 404
        ), "Data leak! Agency 2 could access Agency 1 campaign!"
        print("[PASS] TEST 11 PASSED: Strict multi-tenancy and data isolation verified!")

        print(
            "=== TEST 12: Verify Creator and Administrator dashboards continue working ==="
        )
        # Register new creator to test creator endpoints
        test_cr_email = f"creator_{test_id}@creator.com"
        reg_cr = await client.post(
            "/api/auth/register",
            json={
                "full_name": "Test Creator Flow",
                "email": test_cr_email,
                "password": "Password123!",
                "role": "creator",
            },
        )
        assert reg_cr.status_code == 201
        cr_login = await client.post(
            "/api/auth/login",
            data={"username": test_cr_email, "password": "Password123!"},
        )
        cr_token = cr_login.json()["access_token"]
        cr_headers = {"Authorization": f"Bearer {cr_token}"}

        me_cr = await client.get("/api/auth/me", headers=cr_headers)
        assert me_cr.status_code == 200 and me_cr.json()["role"] == "creator"
        collab_res = await client.get("/api/collaborations", headers=cr_headers)
        assert collab_res.status_code == 200
        print("[PASS] Creator dashboard endpoints working cleanly.")

        # Test agency attempting to access admin route (should be 403 Forbidden)
        admin_guard_check = await client.get("/api/admin/users", headers=headers)
        assert admin_guard_check.status_code == 403
        print("[PASS] Role guard active: Agency account cannot access Administrator endpoints.")

        print("=============================================")
        print("ALL 12 TESTS PASSED PERFECTLY!")
        print("=============================================")


if __name__ == "__main__":
    asyncio.run(test_all_12_requirements())
