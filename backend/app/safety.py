"""Decides if a user may order a dish. The AI cannot skip this."""


def check_dish(user, dish, restaurant):
    """Return None if the dish is safe, or a short reason if it is not."""

    # 1. Closed restaurants cannot take orders
    if not restaurant.is_open:
        return "Restaurant is closed"

    # 2. No dish with something the user is allergic to
    for allergen in user.allergens:
        if allergen in dish.allergens:
            return f"Contains {allergen}"

    # 3. Veg users: only veg (no egg, no meat)
    if user.diet == "veg" and dish.veg_type != "veg":
        return "Not vegetarian"

    # 4. Jain users: only Jain-friendly dishes
    if user.diet == "jain" and not dish.jain_friendly:
        return "Not Jain-friendly"

    # 5. Eggetarian users: veg and egg are fine, meat is not
    if user.diet == "eggetarian" and dish.veg_type == "nonveg":
        return "Contains meat or fish"

    return None
