"""The exact shape of every MCP tool's answer, so AI apps know what to expect."""
from pydantic import BaseModel


class DishOut(BaseModel):
    dish_id: str
    name: str
    price: int
    veg_type: str
    jain_friendly: bool
    spice_level: int
    allergens: list[str]
    rating: float
    eta_minutes: int


class MenuDishOut(DishOut):
    can_order: bool
    reason: str | None


class RestaurantOut(BaseModel):
    restaurant_id: str
    name: str
    cuisine: str
    city: str
    rating: float
    is_open: bool
    open_hours: str


class RestaurantWithDishes(RestaurantOut):
    dishes: list[DishOut]


class SearchOut(BaseModel):
    restaurants: list[RestaurantWithDishes]
    closed_restaurants: list[str]
    hidden_for_safety: dict[str, int]
    note: str | None  # why nothing was found


class MenuOut(RestaurantOut):
    dishes: list[MenuDishOut]


class ItemOut(BaseModel):
    dish_id: str
    name: str
    unit_price: int
    quantity: int


class CartOut(BaseModel):
    restaurant_id: str | None
    restaurant: str | None
    items: list[ItemOut]
    total: int
    eta_minutes: int | None


class PreviewOut(CartOut):
    address: str
    warnings: list[str]
    confirmation_id: str
    expires_at: str


class PlaceOut(BaseModel):
    status: str  # PLACED or NEEDS_SECOND_CONFIRMATION
    message: str
    order_id: str | None
    confirmation_id: str | None
    total: int
    eta_minutes: int | None = None


class OrderOut(BaseModel):
    order_id: str
    status: str
    total: int
    address: str
    eta_minutes: int
    items: list[ItemOut]
