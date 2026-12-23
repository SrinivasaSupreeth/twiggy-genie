"""Run from the backend folder:  python -m pytest"""
from types import SimpleNamespace as Fake

from app.safety import check_dish

OPEN = Fake(is_open=True)
CLOSED = Fake(is_open=False)

LEMON_RICE = Fake(veg_type="veg", jain_friendly=True, allergens=["peanut"])
MASALA_DOSA = Fake(veg_type="veg", jain_friendly=False, allergens=[])
EGG_BIRYANI = Fake(veg_type="egg", jain_friendly=False, allergens=["egg"])
FISH_FRY = Fake(veg_type="nonveg", jain_friendly=False, allergens=[])


def user(diet, *allergens):
    return Fake(diet=diet, allergens=list(allergens))


def test_closed_restaurant():
    assert check_dish(user("nonveg"), MASALA_DOSA, CLOSED) == "Restaurant is closed"


def test_allergen():
    assert check_dish(user("veg", "peanut"), LEMON_RICE, OPEN) == "Contains peanut"
    assert check_dish(user("veg"), LEMON_RICE, OPEN) is None


def test_second_allergen_is_also_checked():
    assert check_dish(user("veg", "soy", "peanut"), LEMON_RICE, OPEN) == "Contains peanut"


def test_veg():
    assert check_dish(user("veg"), MASALA_DOSA, OPEN) is None
    assert check_dish(user("veg"), EGG_BIRYANI, OPEN) == "Not vegetarian"
    assert check_dish(user("veg"), FISH_FRY, OPEN) == "Not vegetarian"


def test_jain():
    assert check_dish(user("jain"), LEMON_RICE, OPEN) is None
    assert check_dish(user("jain"), MASALA_DOSA, OPEN) == "Not Jain-friendly"


def test_eggetarian():
    assert check_dish(user("eggetarian"), EGG_BIRYANI, OPEN) is None
    assert check_dish(user("eggetarian"), FISH_FRY, OPEN) == "Contains meat or fish"
