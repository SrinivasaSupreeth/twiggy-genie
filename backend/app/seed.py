"""Creates the tables and loads the dataset. Safe to run more than once.

Run from the backend folder:  python -m app.seed
"""
import json
from pathlib import Path

from sqlalchemy import func, select, text
from sqlalchemy.dialects.postgresql import insert

from .database import Base, SessionLocal, engine
from .models import Dish, Restaurant

DATA = Path(__file__).resolve().parents[2] / "data" / "twiggy_genie_v1"


def load(session, model, filename):
    """Insert every row. If an id already exists, update it instead."""
    rows = json.loads((DATA / filename).read_text(encoding="utf-8"))
    for start in range(0, len(rows), 500):  # 500 at a time is much faster than one by one
        query = insert(model).values(rows[start:start + 500])
        changes = {c.name: query.excluded[c.name] for c in model.__table__.columns if c.name != "id"}
        session.execute(query.on_conflict_do_update(index_elements=["id"], set_=changes))


def main():
    Base.metadata.create_all(engine)
    with SessionLocal.begin() as session:  # all or nothing
        # create_all makes missing tables, but it does not add a new column to an old table
        session.execute(text(
            "ALTER TABLE confirmations "
            "ADD COLUMN IF NOT EXISTS asked_twice BOOLEAN NOT NULL DEFAULT false"
        ))
        load(session, Restaurant, "restaurants.json")
        load(session, Dish, "dishes.json")
    with SessionLocal() as session:
        print("Restaurants:", session.scalar(select(func.count()).select_from(Restaurant)))
        print("Dishes:", session.scalar(select(func.count()).select_from(Dish)))


if __name__ == "__main__":
    main()
