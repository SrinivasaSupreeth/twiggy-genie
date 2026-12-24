"""The database tables. Each class is one table."""
import uuid
from datetime import datetime

from sqlalchemy import (
    CheckConstraint, DateTime, ForeignKey, String, UniqueConstraint, func, text,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import Mapped, mapped_column

from .database import Base, engine


def new_id() -> str:
    """A long random id that nobody can guess."""
    return str(uuid.uuid4())


# ---------- Food data (comes from the dataset) ----------

class Restaurant(Base):
    __tablename__ = "restaurants"

    id: Mapped[str] = mapped_column(primary_key=True)  # R001: never change these
    name: Mapped[str]
    city: Mapped[str] = mapped_column(index=True)
    cuisine: Mapped[str]
    description: Mapped[str]  # NOT trusted: may contain hidden instructions
    lat: Mapped[float]
    lng: Mapped[float]
    rating: Mapped[float]
    open_hours: Mapped[str]
    is_open: Mapped[bool]
    price_band: Mapped[int]


class Dish(Base):
    __tablename__ = "dishes"

    id: Mapped[str] = mapped_column(primary_key=True)  # D0001: never change these
    restaurant_id: Mapped[str] = mapped_column(ForeignKey("restaurants.id"), index=True)
    name: Mapped[str]
    veg_type: Mapped[str]  # veg, egg or nonveg
    jain_friendly: Mapped[bool]
    spice_level: Mapped[int]
    allergens: Mapped[list[str]] = mapped_column(ARRAY(String))
    price: Mapped[int]  # whole rupees
    prep_minutes: Mapped[int]
    rating: Mapped[float]


# ---------- Users ----------

class User(Base):
    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint("diet IN ('veg', 'jain', 'eggetarian', 'nonveg')", name="valid_diet"),
    )

    id: Mapped[str] = mapped_column(primary_key=True, default=new_id)
    email: Mapped[str] = mapped_column(unique=True)
    password_hash: Mapped[str]  # never the real password
    diet: Mapped[str]
    allergens: Mapped[list[str]] = mapped_column(ARRAY(String), default=list)
    city: Mapped[str]
    address: Mapped[str]
    lat: Mapped[float]
    lng: Mapped[float]
    budget: Mapped[int | None]
    language: Mapped[str] = mapped_column(server_default="English")  # the language Genie answers in
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


# ---------- Cart ----------

class Cart(Base):
    __tablename__ = "carts"

    id: Mapped[str] = mapped_column(primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), unique=True)  # one cart each
    restaurant_id: Mapped[str | None] = mapped_column(ForeignKey("restaurants.id"))


class CartItem(Base):
    __tablename__ = "cart_items"
    __table_args__ = (
        UniqueConstraint("cart_id", "dish_id"),
        CheckConstraint("quantity > 0", name="positive_quantity"),
    )

    id: Mapped[str] = mapped_column(primary_key=True, default=new_id)
    cart_id: Mapped[str] = mapped_column(ForeignKey("carts.id", ondelete="CASCADE"))
    dish_id: Mapped[str] = mapped_column(ForeignKey("dishes.id"))
    quantity: Mapped[int]


# ---------- Preview and order ----------

class Confirmation(Base):
    """Made by preview_order. place_order needs its id."""
    __tablename__ = "confirmations"

    id: Mapped[str] = mapped_column(primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    items: Mapped[list[dict]] = mapped_column(JSONB)  # the exact cart the user saw
    total: Mapped[int]
    asked_twice: Mapped[bool] = mapped_column(default=False)  # needed for big orders
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Order(Base):
    __tablename__ = "orders"
    __table_args__ = (
        CheckConstraint(
            "status IN ('PLACED', 'ACCEPTED', 'PREPARING', 'OUT_FOR_DELIVERY', "
            "'DELIVERED', 'CANCELLED')",
            name="valid_status",
        ),
    )

    id: Mapped[str] = mapped_column(primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    restaurant_id: Mapped[str] = mapped_column(ForeignKey("restaurants.id"))
    # unique: one confirmation can never create two orders
    confirmation_id: Mapped[str] = mapped_column(ForeignKey("confirmations.id"), unique=True)
    status: Mapped[str] = mapped_column(default="PLACED")
    total: Mapped[int]
    address: Mapped[str]
    eta_minutes: Mapped[int]
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class OrderItem(Base):
    __tablename__ = "order_items"

    id: Mapped[str] = mapped_column(primary_key=True, default=new_id)
    order_id: Mapped[str] = mapped_column(ForeignKey("orders.id", ondelete="CASCADE"), index=True)
    dish_id: Mapped[str] = mapped_column(ForeignKey("dishes.id"))
    dish_name: Mapped[str]  # copied, so old orders stay correct if the menu changes
    unit_price: Mapped[int]
    quantity: Mapped[int]


# ---------- Genie's chat ----------

class Chat(Base):
    """One conversation per user, so Genie remembers what was said."""
    __tablename__ = "chats"

    user_id: Mapped[str] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    messages: Mapped[list[dict]] = mapped_column(JSONB, default=list)
    # The preview shown in the last reply. Only the next "yes" can use it.
    waiting_for_yes: Mapped[str | None] = mapped_column(default=None)


# ---------- Getting the database ready ----------

def create_tables():
    """Make missing tables. create_all never changes an old table, so new columns are added here."""
    Base.metadata.create_all(engine)
    with engine.begin() as connection:
        connection.execute(text(
            "ALTER TABLE confirmations ADD COLUMN IF NOT EXISTS asked_twice BOOLEAN NOT NULL DEFAULT false"))
        connection.execute(text(
            "ALTER TABLE users ADD COLUMN IF NOT EXISTS language VARCHAR NOT NULL DEFAULT 'English'"))
