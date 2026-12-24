"""Creates the tables, loads the dataset, and makes one demo account. Safe to run more than once.

Run from the backend folder:  python -m app.seed
"""
import json
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert

from .auth import hash_password
from .database import SessionLocal
from .models import Dish, Restaurant, User, create_tables
from .profile import Profile

DATA = Path(__file__).resolve().parents[2] / "data" / "twiggy_genie_v1"

# A public test login for the judges. It is written in the README on purpose.
DEMO_EMAIL, DEMO_PASSWORD = "demo@example.com", "genie-demo-2026"


def load(session, model, filename):
    """Insert every row. If an id already exists, update it instead."""
    rows = json.loads((DATA / filename).read_text(encoding="utf-8"))
    for start in range(0, len(rows), 500):  # 500 at a time is much faster than one by one
        query = insert(model).values(rows[start:start + 500])
        changes = {c.name: query.excluded[c.name] for c in model.__table__.columns if c.name != "id"}
        session.execute(query.on_conflict_do_update(index_elements=["id"], set_=changes))


def add_demo_user(session):
    if session.scalar(select(User).where(User.email == DEMO_EMAIL)) is None:
        profile = Profile(diet="veg", allergens=["peanut"], city="Bengaluru", budget=500)
        session.add(User(email=DEMO_EMAIL, password_hash=hash_password(DEMO_PASSWORD), **profile.as_columns()))


def main():
    create_tables()
    with SessionLocal.begin() as session:  # all or nothing
        load(session, Restaurant, "restaurants.json")
        load(session, Dish, "dishes.json")
        add_demo_user(session)
    print("Demo login:", DEMO_EMAIL, DEMO_PASSWORD)
    with SessionLocal() as session:
        print("Restaurants:", session.scalar(select(func.count()).select_from(Restaurant)))
        print("Dishes:", session.scalar(select(func.count()).select_from(Dish)))


if __name__ == "__main__":
    main()
