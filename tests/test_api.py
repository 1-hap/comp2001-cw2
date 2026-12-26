"""Automated tests for the ProfileService API.

The database and the Authenticator API are replaced with fakes, so these
tests run anywhere (including GitHub Actions) without the university VPN.
Run with:  pytest -v
"""
import datetime
import decimal
import os
import sys

import pytest
from sqlalchemy.exc import DBAPIError, IntegrityError

os.environ.setdefault("SECRET_KEY", "test-secret-key")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import app as app_module  # noqa: E402
import auth  # noqa: E402
import profiles  # noqa: E402

# Test accounts (the three from the brief)
ACCOUNTS = {
    "grace@plymouth.ac.uk": "ISAD123!",
    "tim@plymouth.ac.uk": "COMP2001!",
    "ada@plymouth.ac.uk": "insecurePassword",
}


class FakeDatabase:
    """Stands in for the CW2 stored procedures."""

    def __init__(self):
        self.users = {
            1: {"UserID": 1, "Username": "Grace Hopper", "Email": "grace@plymouth.ac.uk", "Role": "Admin"},
            2: {"UserID": 2, "Username": "Tim Berners-Lee", "Email": "tim@plymouth.ac.uk", "Role": "Member"},
        }
        self.trails = {1: [1, 4], 2: [2]}
        self.next_id = 3
        self.calls = []

    def profile(self, user_id):
        user = self.users[user_id]
        return {
            "UserID": user_id,
            "Username": user["Username"],
            "RoleName": user["Role"],
            "CreatedAt": datetime.datetime(2026, 12, 21, 16, 47),
            "TotalDistanceKm": decimal.Decimal("86.40"),
        }

    def __call__(self, name, params=None, fetch="none"):
        params = params or {}
        self.calls.append((name, params))
        uid = params.get("UserID")

        if name == "usp_GetUserByEmail":
            for user in self.users.values():
                if user["Email"] == params["Email"]:
                    return {"UserID": user["UserID"], "Username": user["Username"], "Role": user["Role"]}
            return None

        if name == "usp_GetUserProfile":
            return self.profile(uid) if uid in self.users else None

        if name == "usp_GetSavedTrails":
            return [{"TrailID": t, "SavedAt": datetime.datetime(2026, 12, 21)} for t in self.trails.get(uid, [])]

        if name == "usp_CreateUser":
            if any(u["Username"] == params["Username"] for u in self.users.values()):
                raise IntegrityError("EXEC", params, Exception("Violation of UNIQUE KEY constraint 'UQ_Users_Username'"))
            new_id = self.next_id
            self.next_id += 1
            self.users[new_id] = {"UserID": new_id, "Username": params["Username"], "Email": params["Email"], "Role": "Member"}
            return {"UserID": new_id}

        if name in ("usp_UpdateUser", "usp_DeleteUser", "usp_SetUserActivities"):
            if uid not in self.users:
                raise DBAPIError("EXEC", params, Exception("[42000] User not found. (50001)"))
            if name == "usp_DeleteUser":
                del self.users[uid]
            if name == "usp_UpdateUser" and params.get("City") and not params.get("Country"):
                raise DBAPIError("EXEC", params, Exception("[42000] City and country must be given together. (50003)"))
            if name == "usp_SetUserActivities" and "Climbing" in params["Activities"]:
                raise DBAPIError("EXEC", params, Exception("[42000] Unknown activity. (50004)"))
            return None

        raise AssertionError(f"Unexpected procedure {name}")


@pytest.fixture
def fake_db(monkeypatch):
    fake = FakeDatabase()
    monkeypatch.setattr(auth, "call_procedure", fake)
    monkeypatch.setattr(profiles, "call_procedure", fake)
    monkeypatch.setattr(auth, "verify_with_authenticator", lambda e, p: ACCOUNTS.get(e) == p)
    monkeypatch.setattr(profiles.db.session, "rollback", lambda: None)
    return fake


@pytest.fixture
def client():
    return app_module.connex_app.app.test_client()


def login(client, email):
    response = client.post("/api/login", json={"email": email, "password": ACCOUNTS[email]})
    return response.json["token"]


def headers(token):
    return {"Authorization": f"Bearer {token}"}


# ---------------- Authentication ----------------

def test_login_success_returns_token_and_role(client, fake_db):
    response = client.post("/api/login", json={"email": "grace@plymouth.ac.uk", "password": "ISAD123!"})
    assert response.status_code == 200
    assert response.json["role"] == "Admin"
    assert response.json["user_id"] == 1
    assert response.json["token"]


def test_login_wrong_password_is_rejected(client, fake_db):
    response = client.post("/api/login", json={"email": "grace@plymouth.ac.uk", "password": "wrong"})
    assert response.status_code == 401


def test_login_missing_fields_is_rejected(client, fake_db):
    response = client.post("/api/login", json={"email": "grace@plymouth.ac.uk"})
    assert response.status_code == 400


def test_protected_endpoint_needs_token(client, fake_db):
    assert client.get("/api/profiles/1").status_code == 401


def test_invalid_token_is_rejected(client, fake_db):
    assert client.get("/api/profiles/1", headers=headers("not-a-real-token")).status_code == 401


# ---------------- Read ----------------

def test_member_can_read_own_profile(client, fake_db):
    token = login(client, "tim@plymouth.ac.uk")
    response = client.get("/api/profiles/2", headers=headers(token))
    assert response.status_code == 200
    assert response.json["Username"] == "Tim Berners-Lee"
    assert response.json["TotalDistanceKm"] == 86.4


def test_member_cannot_read_another_profile(client, fake_db):
    token = login(client, "tim@plymouth.ac.uk")
    assert client.get("/api/profiles/1", headers=headers(token)).status_code == 403


def test_admin_can_read_any_profile(client, fake_db):
    token = login(client, "grace@plymouth.ac.uk")
    assert client.get("/api/profiles/2", headers=headers(token)).status_code == 200


def test_missing_profile_returns_404(client, fake_db):
    token = login(client, "grace@plymouth.ac.uk")
    assert client.get("/api/profiles/99", headers=headers(token)).status_code == 404


def test_invalid_id_returns_400(client, fake_db):
    token = login(client, "grace@plymouth.ac.uk")
    assert client.get("/api/profiles/0", headers=headers(token)).status_code == 400


def test_saved_trails_are_listed(client, fake_db):
    token = login(client, "grace@plymouth.ac.uk")
    response = client.get("/api/profiles/1/saved-trails", headers=headers(token))
    assert response.status_code == 200
    assert [t["TrailID"] for t in response.json["saved_trails"]] == [1, 4]


# ---------------- Create ----------------

def test_new_user_can_create_profile_with_only_username(client, fake_db):
    token = login(client, "ada@plymouth.ac.uk")  # verified, but no profile yet
    response = client.post("/api/profiles", json={"username": "Ada Lovelace"}, headers=headers(token))
    assert response.status_code == 201
    assert ("usp_CreateUser", {"Username": "Ada Lovelace", "Email": "ada@plymouth.ac.uk"}) in fake_db.calls


def test_user_with_profile_cannot_create_another(client, fake_db):
    token = login(client, "tim@plymouth.ac.uk")
    response = client.post("/api/profiles", json={"username": "Second Tim"}, headers=headers(token))
    assert response.status_code == 409


def test_duplicate_username_returns_409(client, fake_db):
    token = login(client, "ada@plymouth.ac.uk")
    response = client.post("/api/profiles", json={"username": "Grace Hopper"}, headers=headers(token))
    assert response.status_code == 409


def test_username_too_short_returns_400(client, fake_db):
    token = login(client, "ada@plymouth.ac.uk")
    response = client.post("/api/profiles", json={"username": "ab"}, headers=headers(token))
    assert response.status_code == 400


# ---------------- Update ----------------

def test_member_can_update_own_profile(client, fake_db):
    token = login(client, "tim@plymouth.ac.uk")
    response = client.put("/api/profiles/2", json={"bio": "New bio", "units": "Metric"}, headers=headers(token))
    assert response.status_code == 200
    assert ("usp_UpdateUser", {"UserID": 2, "Bio": "New bio", "Units": "Metric"}) in fake_db.calls


def test_member_cannot_change_own_role(client, fake_db):
    token = login(client, "tim@plymouth.ac.uk")
    response = client.put("/api/profiles/2", json={"role": "Admin"}, headers=headers(token))
    assert response.status_code == 403


def test_admin_can_edit_another_profile(client, fake_db):
    token = login(client, "grace@plymouth.ac.uk")
    response = client.put("/api/profiles/2", json={"role": "Admin"}, headers=headers(token))
    assert response.status_code == 200


def test_http_photo_link_is_rejected(client, fake_db):
    token = login(client, "tim@plymouth.ac.uk")
    response = client.put("/api/profiles/2", json={"photo_url": "http://example.com/a.jpg"}, headers=headers(token))
    assert response.status_code == 400


def test_city_without_country_returns_400(client, fake_db):
    token = login(client, "tim@plymouth.ac.uk")
    response = client.put("/api/profiles/2", json={"city": "Leeds"}, headers=headers(token))
    assert response.status_code == 400


def test_empty_update_returns_400(client, fake_db):
    token = login(client, "tim@plymouth.ac.uk")
    assert client.put("/api/profiles/2", json={}, headers=headers(token)).status_code == 400


# ---------------- Activities ----------------

def test_activities_can_be_replaced(client, fake_db):
    token = login(client, "tim@plymouth.ac.uk")
    body = {"activities": [{"name": "Hiking", "skill_level": "Advanced"}, {"name": "Running"}]}
    response = client.put("/api/profiles/2/activities", json=body, headers=headers(token))
    assert response.status_code == 200


def test_unknown_activity_returns_400(client, fake_db):
    token = login(client, "tim@plymouth.ac.uk")
    body = {"activities": [{"name": "Climbing"}]}
    assert client.put("/api/profiles/2/activities", json=body, headers=headers(token)).status_code == 400


def test_invalid_skill_level_returns_400(client, fake_db):
    token = login(client, "tim@plymouth.ac.uk")
    body = {"activities": [{"name": "Hiking", "skill_level": "Expert"}]}
    assert client.put("/api/profiles/2/activities", json=body, headers=headers(token)).status_code == 400


# ---------------- Delete ----------------

def test_member_can_delete_own_profile(client, fake_db):
    token = login(client, "tim@plymouth.ac.uk")
    assert client.delete("/api/profiles/2", headers=headers(token)).status_code == 204
    assert 2 not in fake_db.users


def test_member_cannot_delete_another_profile(client, fake_db):
    token = login(client, "tim@plymouth.ac.uk")
    assert client.delete("/api/profiles/1", headers=headers(token)).status_code == 403


def test_admin_deleting_missing_profile_returns_404(client, fake_db):
    token = login(client, "grace@plymouth.ac.uk")
    assert client.delete("/api/profiles/99", headers=headers(token)).status_code == 404
