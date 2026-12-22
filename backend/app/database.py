"""Connects the app to Postgres."""
import os

from dotenv import find_dotenv, load_dotenv
from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker

load_dotenv(find_dotenv(usecwd=True))

url = os.getenv("DATABASE_URL")
if not url:
    raise RuntimeError("DATABASE_URL is missing. Add it to your .env file.")

# Neon gives "postgresql://..."; SQLAlchemy needs to know we use the psycopg driver.
for prefix in ("postgres://", "postgresql://"):
    if url.startswith(prefix):
        url = "postgresql+psycopg://" + url[len(prefix):]
        break

# pool_pre_ping: free databases go to sleep, so test the connection before using it.
engine = create_engine(url, pool_pre_ping=True)
SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)


class Base(DeclarativeBase):
    """Every table class inherits from this."""
