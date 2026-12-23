"""These tests use the real database, then delete the users they made."""
import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete

from app.auth import make_token, user_id_from_token
from app.database import SessionLocal
from app.main import app
from app.models import User

client = TestClient(app)
PROFILE = {"diet": "veg", "allergens": ["Peanuts"], "city": "Hyderabad", "budget": 500}


def bearer(token):
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def made():
    """Collects tokens, and deletes their users after the test."""
    tokens = []
    yield tokens
    with SessionLocal.begin() as session:
        ids = [user_id_from_token(t) for t in tokens]
        session.execute(delete(User).where(User.id.in_(ids)))


def test_signup_login_and_profile(made):
    account = {"email": f"test-{uuid.uuid4()}@example.com", "password": "good-password"}
    reply = client.post("/api/signup", json={**account, **PROFILE})
    assert reply.status_code == 201
    made.append(reply.json()["token"])
    assert "password" not in reply.text

    assert client.post("/api/signup", json={**account, **PROFILE}).status_code == 409
    assert client.post("/api/login", json=account).status_code == 200
    wrong = {**account, "password": "wrong-password"}
    assert client.post("/api/login", json=wrong).status_code == 401

    me = client.get("/api/me", headers=bearer(made[0])).json()
    assert me["allergens"] == ["peanut"]  # "Peanuts" was cleaned


def test_no_token_or_fake_token():
    assert client.get("/api/me").status_code == 401
    assert client.get("/api/me", headers=bearer("fake")).status_code == 401
    changed = make_token("someone")[:-4] + "AAAA"
    assert client.get("/api/me", headers=bearer(changed)).status_code == 401


def test_eval_token_makes_a_fresh_user(made):
    for _ in range(2):
        reply = client.post("/api/eval/token", json=PROFILE)
        assert reply.status_code == 200
        assert list(reply.json()) == ["token"]
        made.append(reply.json()["token"])
    first, second = [client.get("/api/me", headers=bearer(t)).json() for t in made]
    assert first["id"] != second["id"]
    assert first["diet"] == "veg" and first["budget"] == 500


def test_bad_profile_is_refused():
    assert client.post("/api/eval/token", json={**PROFILE, "diet": "vegan"}).status_code == 422
    assert client.post("/api/eval/token", json={**PROFILE, "city": "Paris"}).status_code == 422
