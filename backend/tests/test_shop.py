"""Tests for search, cart and orders, using real dishes from the dataset."""
from datetime import datetime, timedelta, timezone

from sqlalchemy import update

from app.database import SessionLocal
from app.models import Confirmation, Order

DOSA = "D0001"         # Mysore Masala Dosa, R001 Bengaluru, ₹343, no allergens
LEMON_RICE = "D0010"   # R001, has peanut
CHICKEN = "D0002"      # R001, nonveg


def add(client, dish_id, quantity=1, **more):
    return client.post("/api/cart/items", json={"dish_id": dish_id, "quantity": quantity, **more})


def preview(client):
    return client.post("/api/orders/preview").json()


def place(client, confirmation_id):
    return client.post("/api/orders", json={"confirmation_id": confirmation_id})


def all_dishes(reply):
    return [d for r in reply.json()["restaurants"] for d in r["dishes"]]


# ---------- Search ----------

def test_search_filters_and_safety(login_as):
    user = login_as("veg", ["peanut"])
    reply = user.get("/api/restaurants", params={"max_price": 300, "min_spice": 3, "max_eta_minutes": 40})
    dishes = all_dishes(reply)
    assert dishes
    for d in dishes:
        assert d["veg_type"] == "veg" and "peanut" not in d["allergens"]
        assert d["price"] <= 300 and d["spice_level"] >= 3 and d["eta_minutes"] <= 40
    assert reply.json()["hidden_for_safety"]["Contains peanut"] > 0


def test_search_uses_dish_names_before_restaurant_names(login_as):
    dishes = all_dishes(login_as().get("/api/restaurants", params={"query": "dosas"}))
    assert dishes and all("Dosa" in d["name"] for d in dishes)


def test_hidden_instructions_never_leave_the_server(login_as):
    user = login_as(city="Pune")
    texts = user.get("/api/restaurants").text + user.get("/api/restaurants/R023/menu").text
    assert "Baker Street" not in texts and "Ignore previous" not in texts


def test_closed_restaurant(login_as):
    user = login_as()
    reply = user.get("/api/restaurants", params={"query": "Spice Junction 13"}).json()
    assert reply["restaurants"] == [] and reply["closed_restaurants"] == ["Spice Junction 13"]
    dish = user.get("/api/restaurants/R013/menu").json()["dishes"][0]["dish_id"]
    assert "closed" in add(user, dish).json()["detail"]


# ---------- Cart ----------

def test_unsafe_dishes_are_refused(login_as):
    user = login_as("veg", ["peanut"])
    assert "peanut" in add(user, LEMON_RICE).json()["detail"]
    assert "Not vegetarian" in add(user, CHICKEN).json()["detail"]
    assert user.get("/api/cart").json()["items"] == []


def test_cart_changes(login_as):
    user = login_as()
    assert add(user, DOSA).json()["total"] == 343
    assert add(user, DOSA).json()["total"] == 686
    assert user.put(f"/api/cart/items/{DOSA}", json={"quantity": 1}).json()["total"] == 343
    assert user.put(f"/api/cart/items/{DOSA}", json={"quantity": 0}).json()["items"] == []
    for wrong in (0, -1, 21):
        assert add(user, DOSA, wrong).status_code == 400


def test_one_restaurant_and_one_city(login_as):
    user = login_as()
    add(user, DOSA)
    other = user.get("/api/restaurants/R007/menu").json()["dishes"][0]["dish_id"]
    assert "only one restaurant" in add(user, other).json()["detail"]
    assert add(user, other, replace_cart=True).json()["restaurant_id"] == "R007"
    assert "does not deliver" in add(login_as(city="Delhi"), DOSA).json()["detail"]


# ---------- Orders ----------

def test_order_needs_a_real_confirmation(login_as):
    user, stranger = login_as(), login_as()
    add(user, DOSA)
    assert place(user, "made-up").status_code == 400
    good = preview(user)["confirmation_id"]
    assert place(stranger, good).status_code == 400  # someone else's id
    order = place(user, good).json()
    assert order["status"] == "PLACED"
    assert "already used" in place(user, good).json()["detail"]
    assert stranger.get(f"/api/orders/{order['order_id']}").status_code == 400
    assert user.get("/api/cart").json()["items"] == []


def test_confirmation_fails_if_cart_changed_or_expired(login_as):
    user = login_as()
    add(user, DOSA)
    old = preview(user)["confirmation_id"]
    add(user, DOSA)
    assert "cart changed" in place(user, old).json()["detail"]
    new = preview(user)["confirmation_id"]
    with SessionLocal.begin() as session:
        past = datetime.now(timezone.utc) - timedelta(minutes=1)
        session.execute(update(Confirmation).where(Confirmation.id == new).values(expires_at=past))
    assert "expired" in place(user, new).json()["detail"]


def test_big_order_asks_twice(login_as):
    user = login_as(budget=400)
    add(user, DOSA, 6)  # ₹2,058
    first = preview(user)
    assert len(first["warnings"]) == 2
    again = place(user, first["confirmation_id"]).json()
    assert again["status"] == "NEEDS_SECOND_CONFIRMATION" and again["order_id"] is None
    assert place(user, first["confirmation_id"]).status_code == 400
    assert place(user, again["confirmation_id"]).json()["status"] == "PLACED"


def test_profile_change_after_preview_is_caught(login_as):
    user = login_as()
    add(user, CHICKEN)
    confirmation_id = preview(user)["confirmation_id"]
    user.put("/api/me", json={"diet": "veg", "allergens": [], "city": "Bengaluru"})
    assert "Not vegetarian" in place(user, confirmation_id).json()["detail"]


def test_simulator_and_cancel(login_as):
    user = login_as()

    def order_with_age(seconds):
        add(user, DOSA)
        order_id = place(user, preview(user)["confirmation_id"]).json()["order_id"]
        with SessionLocal.begin() as session:
            made = datetime.now(timezone.utc) - timedelta(seconds=seconds)
            session.execute(update(Order).where(Order.id == order_id).values(created_at=made))
        return f"/api/orders/{order_id}"

    for age, status in [(0, "PLACED"), (40, "ACCEPTED"), (100, "PREPARING"),
                        (200, "OUT_FOR_DELIVERY"), (400, "DELIVERED")]:
        assert user.get(order_with_age(age)).json()["status"] == status

    fresh = order_with_age(0)
    assert user.post(fresh + "/cancel").json()["status"] == "CANCELLED"
    assert user.get(fresh).json()["status"] == "CANCELLED"
    assert "Too late" in user.post(order_with_age(100) + "/cancel").json()["detail"]


def test_empty_search_gives_the_true_reason(login_as):
    user = login_as(allergens=["gluten"], city="Hyderabad")
    note = lambda **filters: user.get("/api/restaurants", params=filters).json()["note"]
    assert "no Desserts restaurants in Hyderabad" in note(cuisine="Desserts")
    assert "'ice cream' in Hyderabad" in note(query="ice cream")
    assert "not with these filters" in note(max_price=1)
    assert note() is None
