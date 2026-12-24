"""Suggestions that fit the time of day and the weather. No AI is used here, only rules.

Weather data: Open-Meteo.com (free, no key). The web page asks for it and sends it to us, because
the service often refuses our free server, which shares its address with many other apps.
Without the page (for example in the evals) we ask ourselves. If nobody answers, we use only the time.
"""
import time
from datetime import datetime, timedelta, timezone

import httpx
from sqlalchemy import select

from .models import Dish, Restaurant
from .profile import CITIES
from .safety import check_dish
from .shop import show_dish

INDIA = timezone(timedelta(hours=5, minutes=30))
WEATHER_LIFE = 30 * 60  # ask for the weather of a city at most once in 30 minutes
saved_weather = {}  # city -> (when we asked, answer)

# (from this hour, name of the meal, dishes that suit it)
MEALS = [
    (0, "late night", ["Idli Sambar", "Millet Khichdi", "Jeera Rice", "Fruit Custard", "Veg Hakka Noodles"]),
    (5, "breakfast", ["Idli Sambar", "Masala Dosa", "Rava Upma", "Medu Vada", "Aloo Paratha", "Millet Khichdi", "Vada Pav"]),
    (11, "lunch", ["Veg Thali", "Lemon Rice", "Veg Dum Biryani", "Hyderabadi Chicken Biryani", "Dal Makhani",
                   "Chole Bhature", "Quinoa Salad", "Grilled Chicken Bowl", "Veg Hakka Noodles"]),
    (16, "evening snack", ["Vada Pav", "Pav Bhaji", "Bhel Puri", "Pani Puri", "Chicken Kathi Roll", "Medu Vada",
                           "Sprouts Chaat", "Gulab Jamun", "Fish Fry", "Veg Manchurian"]),
    (19, "dinner", ["Paneer Butter Masala", "Butter Chicken", "Kadai Paneer", "Paneer Biryani", "Mutton Biryani",
                    "Masala Dosa", "Prawn Curry", "Veg Thali", "Schezwan Fried Rice", "Chilli Paneer"]),
]


def meal_at(hour):
    """The last meal in the list that has already started."""
    return [meal for meal in MEALS if meal[0] <= hour][-1]


def ask_weather(city):
    """{"temperature": 29, "raining": False}, or None if the weather service does not answer."""
    lat, lng = CITIES[city]
    url = f"https://api.open-meteo.com/v1/forecast?latitude={lat}&longitude={lng}&current=temperature_2m,precipitation"
    try:
        now = httpx.get(url, timeout=2).raise_for_status().json()["current"]
        return {"temperature": round(now["temperature_2m"]), "raining": now["precipitation"] > 0}
    except (httpx.HTTPError, ValueError, KeyError, TypeError) as error:
        print(f"No weather for {city}: {error!r}")
        return None


def weather_in(city):
    asked, answer = saved_weather.get(city, (0, None))
    if not asked or time.time() - asked > WEATHER_LIFE:
        answer = ask_weather(city)
        saved_weather[city] = (time.time(), answer)
    return answer


def right_now(city, weather=None):
    """One line that a person or the AI can read."""
    now = datetime.now(INDIA)
    line = f"{now:%A}, {now:%I:%M %p}".replace(", 0", ", ") + f" in {city}, {meal_at(now.hour)[1]} time"
    weather = weather or weather_in(city)
    if weather:
        line += f", {weather['temperature']}°C" + (" and raining" if weather["raining"] else "")
    return line


def fits_weather(dish, weather):
    """Spicy food for rain or cold, mild food for heat, anything on a normal day."""
    if not weather:
        return True
    if weather["raining"] or weather["temperature"] <= 20:
        return dish.spice_level >= 2
    if weather["temperature"] >= 32:
        return dish.spice_level <= 2
    return True


def suggest(session, user, weather=None):
    """Up to 3 different dishes that are open, safe, inside the budget, and fit this moment."""
    wanted = meal_at(datetime.now(INDIA).hour)[2]
    weather = weather or weather_in(user.city)
    rows = session.execute(
        select(Dish, Restaurant).join(Restaurant, Dish.restaurant_id == Restaurant.id)
        .where(Restaurant.city == user.city)
    ).all()

    options = []
    for dish, restaurant in rows:
        kind = dish.name.split(" (")[0]  # "Masala Dosa (Special)" -> "Masala Dosa"
        too_costly = user.budget is not None and dish.price > user.budget
        if too_costly or check_dish(user, dish, restaurant):
            continue
        # best match first: right meal, then right weather, then rating
        rank = (kind in wanted, fits_weather(dish, weather), dish.rating)
        options.append((rank, kind, dish, restaurant))
    options.sort(key=lambda option: option[0], reverse=True)

    chosen = {}
    for _, kind, dish, restaurant in options:
        chosen.setdefault(kind, {**show_dish(user, dish, restaurant), "restaurant": restaurant.name})
        if len(chosen) == 3:
            break
    return {"now": right_now(user.city, weather), "weather_known": bool(weather), "dishes": list(chosen.values())}
