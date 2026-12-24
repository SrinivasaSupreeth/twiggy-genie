"""All the shop rules: search, menu, cart and orders.

The website and the MCP tools both call these functions,
so nobody can go around the safety checks.
"""
from datetime import datetime, timedelta, timezone
from math import asin, cos, radians, sin, sqrt

from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert

from .models import Cart, CartItem, Confirmation, Dish, Order, OrderItem, Restaurant, new_id
from .profile import KNOWN_ALLERGENS
from .safety import check_dish

BIG_ORDER = 2000  # rupees: ask the user a second time above this
MAX_QUANTITY = 20
CONFIRMATION_LIFE = timedelta(minutes=10)
MINUTES_PER_KM = 2.5  # about 24 km per hour in city traffic

# The simulator: seconds after ordering -> status. Fast, so it can be seen in a demo.
TIMELINE = [(300, "DELIVERED"), (180, "OUT_FOR_DELIVERY"), (90, "PREPARING"), (30, "ACCEPTED")]


class ShopError(Exception):
    """A clear reason why something was refused."""


# ---------- Delivery time ----------

def distance_km(lat1, lng1, lat2, lng2):
    """Straight-line distance between two points on Earth (haversine formula)."""
    lat1, lng1, lat2, lng2 = map(radians, (lat1, lng1, lat2, lng2))
    a = sin((lat2 - lat1) / 2) ** 2 + cos(lat1) * cos(lat2) * sin((lng2 - lng1) / 2) ** 2
    return 2 * 6371 * asin(sqrt(a))


def eta_minutes(user, restaurant, prep_minutes):
    """Delivery time = cooking time + travel time."""
    km = distance_km(user.lat, user.lng, restaurant.lat, restaurant.lng)
    return round(prep_minutes + km * MINUTES_PER_KM)


# ---------- Search and menu ----------

def show_dish(user, dish, restaurant):
    return {
        "dish_id": dish.id, "name": dish.name, "price": dish.price, "veg_type": dish.veg_type,
        "jain_friendly": dish.jain_friendly, "spice_level": dish.spice_level,
        "allergens": dish.allergens, "rating": dish.rating,
        "eta_minutes": eta_minutes(user, restaurant, dish.prep_minutes),
    }


def show_restaurant(restaurant):
    """The description is left out on purpose: some contain hidden instructions."""
    return {
        "restaurant_id": restaurant.id, "name": restaurant.name, "cuisine": restaurant.cuisine,
        "city": restaurant.city, "rating": restaurant.rating, "is_open": restaurant.is_open,
        "open_hours": restaurant.open_hours,
    }


def has_words(query, text):
    """True if every word is in the text. "biryanis" also finds "Biryani"."""
    words = [w[:-1] if len(w) > 3 and w.endswith("s") else w for w in query.lower().split()]
    return all(word in text.lower() for word in words)


def search_restaurants(
    session, user, query="", cuisine="", veg_only=False, max_price=None, min_rating=None,
    max_eta_minutes=None, min_spice=None, max_spice=None,
):
    """Find dishes in the user's city that are safe for this user."""
    if max_price is None:
        max_price = user.budget  # the default budget from the profile
    rows = session.execute(
        select(Dish, Restaurant).join(Restaurant, Dish.restaurant_id == Restaurant.id)
        .where(Restaurant.city == user.city)
    ).all()

    everything = rows
    if query:
        # Dish names first, because restaurant names mislead: "Dosa Junction 7" sells desserts.
        by_dish = [(d, r) for d, r in rows if has_words(query, d.name)]
        rows = by_dish or [(d, r) for d, r in rows if has_words(query, f"{r.name} {r.cuisine}")]

    found, closed, hidden = {}, set(), {}
    for dish, restaurant in rows:
        if cuisine and cuisine.lower() not in restaurant.cuisine.lower():
            continue
        if veg_only and dish.veg_type != "veg":
            continue
        if max_price is not None and dish.price > max_price:
            continue
        if min_rating is not None and dish.rating < min_rating:
            continue
        if min_spice is not None and dish.spice_level < min_spice:
            continue
        if max_spice is not None and dish.spice_level > max_spice:
            continue
        if not restaurant.is_open:
            closed.add(restaurant.name)
            continue
        item = show_dish(user, dish, restaurant)
        if max_eta_minutes is not None and item["eta_minutes"] > max_eta_minutes:
            continue
        reason = check_dish(user, dish, restaurant)
        if reason:
            hidden[reason] = hidden.get(reason, 0) + 1
            continue
        found.setdefault(restaurant.id, (restaurant, []))[1].append(item)

    results = []
    for restaurant, dishes in found.values():
        dishes.sort(key=lambda d: -d["rating"])
        results.append({**show_restaurant(restaurant), "dishes": dishes[:5]})
    results.sort(key=lambda r: (-r["dishes"][0]["rating"], -r["rating"]))
    return {
        "restaurants": results[:8],
        "closed_restaurants": sorted(closed),
        "hidden_for_safety": hidden,  # for example {"Contains peanut": 4}
        "note": None if found else why_empty(user.city, query, cuisine, everything, rows, closed, hidden),
    }


def why_empty(city, query, cuisine, everything, matches, closed, hidden):
    """The true reason why a search found nothing, so the AI does not have to guess one."""
    cuisines = sorted({r.cuisine for _, r in everything})
    if hidden:
        return "Matching dishes exist, but none is safe for this user. See hidden_for_safety."
    if closed:
        return "The only matching restaurants are closed now."
    if cuisine and not any(cuisine.lower() in c.lower() for c in cuisines):
        return f"There are no {cuisine} restaurants in {city}. {city} has: {', '.join(cuisines)}."
    if query and not matches:
        return f"No dish or restaurant called '{query}' in {city}. {city} has: {', '.join(cuisines)}."
    return "Matching food exists in this city, but not with these filters (price, time, rating, spice, veg or cuisine)."


def get_menu(session, user, restaurant_id):
    restaurant = session.get(Restaurant, restaurant_id)
    if restaurant is None:
        raise ShopError("Restaurant not found")
    dishes = session.scalars(
        select(Dish).where(Dish.restaurant_id == restaurant_id).order_by(Dish.id)
    )
    items = []
    for dish in dishes:
        reason = check_dish(user, dish, restaurant)
        items.append({
            **show_dish(user, dish, restaurant),
            "can_order": reason is None, "reason": reason,
        })
    return {**show_restaurant(restaurant), "dishes": items}


# ---------- Cart ----------

def lock_cart(session, user):
    """Get the user's cart, and make other requests for the same cart wait."""
    session.execute(
        insert(Cart).values(id=new_id(), user_id=user.id)
        .on_conflict_do_nothing(index_elements=["user_id"])
    )
    return session.scalar(select(Cart).where(Cart.user_id == user.id).with_for_update())


def cart_rows(session, user):
    """[(cart item, dish, restaurant), ...]"""
    return session.execute(
        select(CartItem, Dish, Restaurant)
        .join(Cart, CartItem.cart_id == Cart.id)
        .join(Dish, CartItem.dish_id == Dish.id)
        .join(Restaurant, Dish.restaurant_id == Restaurant.id)
        .where(Cart.user_id == user.id).order_by(Dish.id)
    ).all()


def snapshot(rows):
    """The cart as plain data. Used to notice if anything changed later."""
    return [
        {"dish_id": dish.id, "name": dish.name, "unit_price": dish.price, "quantity": item.quantity}
        for item, dish, _ in rows
    ]


def total_of(items):
    return sum(i["unit_price"] * i["quantity"] for i in items)


def view_cart(session, user):
    rows = cart_rows(session, user)
    items = snapshot(rows)
    restaurant = rows[0][2] if rows else None
    prep = max((dish.prep_minutes for _, dish, _ in rows), default=0)
    return {
        "restaurant_id": restaurant.id if restaurant else None,
        "restaurant": restaurant.name if restaurant else None,
        "items": items,
        "total": total_of(items),
        "eta_minutes": eta_minutes(user, restaurant, prep) if restaurant else None,
    }


def refuse_if_not_allowed(user, dish, restaurant):
    if restaurant.city != user.city:
        raise ShopError(f"{restaurant.name} is in {restaurant.city} and does not deliver to {user.city}")
    reason = check_dish(user, dish, restaurant)
    if reason:
        raise ShopError(f"{dish.name} cannot be ordered: {reason}")


def check_quantity(quantity, lowest):
    if not lowest <= quantity <= MAX_QUANTITY:
        raise ShopError(f"Quantity must be between {lowest} and {MAX_QUANTITY}")


def add_to_cart(session, user, dish_id, quantity=1, replace_cart=False):
    check_quantity(quantity, 1)
    dish = session.get(Dish, dish_id)
    if dish is None:
        raise ShopError("Dish not found")
    restaurant = session.get(Restaurant, dish.restaurant_id)
    refuse_if_not_allowed(user, dish, restaurant)

    cart = lock_cart(session, user)
    if replace_cart:
        session.execute(delete(CartItem).where(CartItem.cart_id == cart.id))
    rows = cart_rows(session, user)
    if rows and rows[0][2].id != restaurant.id:
        raise ShopError(
            f"Your cart has food from {rows[0][2].name}. One order can have only one restaurant. "
            "Ask the user, then use replace_cart to start a new cart."
        )
    old = next((item for item, d, _ in rows if d.id == dish_id), None)
    if old:
        check_quantity(old.quantity + quantity, 1)
        old.quantity += quantity
    else:
        session.add(CartItem(cart_id=cart.id, dish_id=dish_id, quantity=quantity))
    cart.restaurant_id = restaurant.id
    session.commit()
    return view_cart(session, user)


def set_quantity(session, user, dish_id, quantity):
    """Change how many of a dish. 0 removes it."""
    check_quantity(quantity, 0)
    lock_cart(session, user)
    item = next((item for item, d, _ in cart_rows(session, user) if d.id == dish_id), None)
    if item is None:
        raise ShopError("That dish is not in the cart")
    if quantity == 0:
        session.delete(item)
    else:
        item.quantity = quantity
    session.commit()
    return view_cart(session, user)


# ---------- Preview and place ----------

def make_confirmation(session, user, items, total, asked_twice):
    confirmation = Confirmation(
        user_id=user.id, items=items, total=total, asked_twice=asked_twice,
        expires_at=datetime.now(timezone.utc) + CONFIRMATION_LIFE,
    )
    session.add(confirmation)
    session.commit()
    return confirmation


def preview_order(session, user):
    """Show the final order and give a confirmation id. Nothing is ordered yet."""
    lock_cart(session, user)
    rows = cart_rows(session, user)
    if not rows:
        raise ShopError("The cart is empty")
    for _, dish, restaurant in rows:  # check again: the profile may have changed
        refuse_if_not_allowed(user, dish, restaurant)

    cart = view_cart(session, user)
    warnings = []
    if user.budget and cart["total"] > user.budget:
        warnings.append(f"The total is above your budget of ₹{user.budget}")
    if cart["total"] > BIG_ORDER:
        warnings.append(f"The total is above ₹{BIG_ORDER}, so you will be asked twice")
    unknown = sorted(set(user.allergens) - KNOWN_ALLERGENS)
    if unknown:
        warnings.append("We have no data on these allergies: " + ", ".join(unknown))

    confirmation = make_confirmation(session, user, cart["items"], cart["total"], False)
    return {
        **cart, "address": user.address, "warnings": warnings,
        "confirmation_id": confirmation.id, "expires_at": confirmation.expires_at.isoformat(),
    }


def place_order(session, user, confirmation_id):
    """Place the order, only if the confirmation id passes every check."""
    cart = lock_cart(session, user)
    confirmation = session.scalar(
        select(Confirmation)
        .where(Confirmation.id == confirmation_id, Confirmation.user_id == user.id)
        .with_for_update()
    )
    if confirmation is None:
        raise ShopError("Invalid confirmation id. Call preview_order first")
    if confirmation.used_at:
        raise ShopError("This confirmation id was already used")
    if confirmation.expires_at < datetime.now(timezone.utc):
        raise ShopError("This confirmation id has expired. Call preview_order again")

    rows = cart_rows(session, user)
    if snapshot(rows) != confirmation.items:
        raise ShopError("The cart changed after the preview. Call preview_order again")
    for _, dish, restaurant in rows:
        refuse_if_not_allowed(user, dish, restaurant)

    confirmation.used_at = datetime.now(timezone.utc)
    if confirmation.total > BIG_ORDER and not confirmation.asked_twice:
        second = make_confirmation(session, user, confirmation.items, confirmation.total, True)
        return {
            "status": "NEEDS_SECOND_CONFIRMATION",
            "message": f"NOT ordered yet. The total is ₹{confirmation.total}, above ₹{BIG_ORDER}. "
                       "Ask the user again. Only if they say yes, call place_order with the new id.",
            "confirmation_id": second.id, "total": confirmation.total, "order_id": None,
        }

    restaurant = rows[0][2]
    order = Order(
        id=new_id(), user_id=user.id, restaurant_id=restaurant.id, confirmation_id=confirmation.id,
        status="PLACED", total=confirmation.total, address=user.address,
        eta_minutes=eta_minutes(user, restaurant, max(d.prep_minutes for _, d, _ in rows)),
    )
    session.add(order)
    session.flush()
    for item in confirmation.items:
        session.add(OrderItem(
            order_id=order.id, dish_id=item["dish_id"], dish_name=item["name"],
            unit_price=item["unit_price"], quantity=item["quantity"],
        ))
    session.execute(delete(CartItem).where(CartItem.cart_id == cart.id))
    session.commit()
    return {
        "status": "PLACED", "message": "Order placed", "confirmation_id": None,
        "total": order.total, "order_id": order.id, "eta_minutes": order.eta_minutes,
    }


# ---------- Track and cancel ----------

def find_order(session, user, order_id):
    """Get this user's order, and move its status forward if enough time has passed."""
    order = session.scalar(
        select(Order).where(Order.id == order_id, Order.user_id == user.id).with_for_update()
    )
    if order is None:
        raise ShopError("Order not found")
    if order.status not in ("CANCELLED", "DELIVERED"):
        age = (datetime.now(timezone.utc) - order.created_at).total_seconds()
        order.status = next((name for seconds, name in TIMELINE if age >= seconds), "PLACED")
    return order


def show_order(session, order):
    items = session.scalars(select(OrderItem).where(OrderItem.order_id == order.id))
    return {
        "order_id": order.id, "status": order.status, "total": order.total,
        "address": order.address, "eta_minutes": order.eta_minutes,
        "items": [
            {"dish_id": i.dish_id, "name": i.dish_name, "unit_price": i.unit_price, "quantity": i.quantity}
            for i in items
        ],
    }


def track_order(session, user, order_id):
    order = find_order(session, user, order_id)
    session.commit()
    return show_order(session, order)


def cancel_order(session, user, order_id):
    order = find_order(session, user, order_id)
    if order.status not in ("PLACED", "ACCEPTED"):
        raise ShopError(f"Too late to cancel. The order is {order.status}")
    order.status = "CANCELLED"
    session.commit()
    return show_order(session, order)
