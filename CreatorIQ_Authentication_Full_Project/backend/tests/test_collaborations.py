from tests.conftest import make_user

URL = "/api/collaborations"


def test_requires_auth(client):
    assert client.get(URL).status_code == 401


def test_non_creator_forbidden(client):
    h = make_user(client, "ag@example.com", "agency")
    assert client.get(URL, headers=h).status_code == 403


def test_crud_flow(client, user_a):
    r = client.post(URL, json={"brand_name": "  Acme   Co ", "budget": 5000, "currency": "INR",
                               "contact_email": "pr@acme.com", "due_date": "2026-12-01"}, headers=user_a)
    assert r.status_code == 201, r.text
    item = r.json()
    assert item["brand_name"] == "Acme Co" and item["status"] == "pitched"
    r = client.patch(f"{URL}/{item['id']}", json={"status": "active", "notes": "Call Monday"}, headers=user_a)
    assert r.status_code == 200 and r.json()["status"] == "active" and r.json()["budget"] == 5000
    assert len(client.get(URL, headers=user_a).json()) == 1
    assert client.delete(f"{URL}/{item['id']}", headers=user_a).json() == {"deleted": True}
    assert client.get(URL, headers=user_a).json() == []


def test_validation(client, user_a):
    assert client.post(URL, json={"brand_name": "   "}, headers=user_a).status_code == 422
    assert client.post(URL, json={"brand_name": "X", "status": "bogus"}, headers=user_a).status_code == 422
    assert client.post(URL, json={"brand_name": "X", "budget": -1}, headers=user_a).status_code == 422
    assert client.post(URL, json={"brand_name": "X", "currency": "dollars"}, headers=user_a).status_code == 422


def test_users_cannot_touch_each_others_records(client, user_a, user_b):
    cid = client.post(URL, json={"brand_name": "Private"}, headers=user_a).json()["id"]
    assert client.get(URL, headers=user_b).json() == []
    assert client.patch(f"{URL}/{cid}", json={"status": "declined"}, headers=user_b).status_code == 404
    assert client.delete(f"{URL}/{cid}", headers=user_b).status_code == 404
    assert client.get(URL, headers=user_a).json()[0]["status"] == "pitched"
