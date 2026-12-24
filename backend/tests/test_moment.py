"""Tests the suggestions for the time of day and the weather."""
import pytest

from app import moment


@pytest.mark.parametrize("hour, meal", [(2, "late night"), (8, "breakfast"), (13, "lunch"), (17, "evening snack"), (21, "dinner")])
def test_meal_for_each_hour(hour, meal):
    assert moment.meal_at(hour)[1] == meal


@pytest.mark.parametrize("city", moment.CITIES)
def test_suggestions_are_always_safe(login_as, city):
    user = login_as(diet="jain", allergens=["peanut", "gluten"], city=city, budget=400)
    dishes = user.get("/api/suggestions").json()["dishes"]
    assert dishes
    for dish in dishes:
        assert dish["jain_friendly"] and dish["price"] <= 400
        assert not {"peanut", "gluten"} & set(dish["allergens"])


def test_rain_brings_spicier_food_than_heat(login_as, weather):
    user = login_as(city="Mumbai")
    weather.update(raining=True)
    rainy = user.get("/api/suggestions").json()
    assert "raining" in rainy["now"] and all(d["spice_level"] >= 2 for d in rainy["dishes"])
    weather.update(raining=False, temperature=36)
    assert all(d["spice_level"] <= 2 for d in user.get("/api/suggestions").json()["dishes"])


def test_works_without_weather(login_as, monkeypatch):
    monkeypatch.setattr(moment, "weather_in", lambda city: None)
    reply = login_as().get("/api/suggestions").json()
    assert reply["dishes"] and "°C" not in reply["now"]
