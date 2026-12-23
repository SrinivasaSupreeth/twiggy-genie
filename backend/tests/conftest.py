"""Shared test helpers. Every user made here is deleted after the test."""
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete

from app.auth import user_id_from_token
from app.database import SessionLocal
from app.main import app
from app.models import Cart, Confirmation, Order, User


@pytest.fixture
def login_as():
    """login_as(diet="veg") returns a web client that is logged in as a new user."""
    ids = []

    def make(diet="nonveg", allergens=(), city="Bengaluru", budget=None):
        client = TestClient(app)
        profile = {"diet": diet, "allergens": list(allergens), "city": city, "budget": budget}
        token = client.post("/api/eval/token", json=profile).json()["token"]
        client.headers["Authorization"] = f"Bearer {token}"
        client.user_id = user_id_from_token(token)
        ids.append(client.user_id)
        return client

    yield make
    with SessionLocal.begin() as session:
        for table in (Order, Confirmation, Cart):
            session.execute(delete(table).where(table.user_id.in_(ids)))
        session.execute(delete(User).where(User.id.in_(ids)))
