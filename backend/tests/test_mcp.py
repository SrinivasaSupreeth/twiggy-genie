"""Uses the MCP server the same way an AI app does: messages sent to /mcp."""
import pytest
from fastapi.testclient import TestClient

from app.main import app

HEADERS = {"accept": "application/json, text/event-stream", "mcp-protocol-version": "2025-06-18"}
REQUIRED = {"search_restaurants", "get_menu", "add_to_cart", "view_cart", "preview_order",
            "place_order", "track_order", "cancel_order"}


@pytest.fixture(scope="module")
def web():
    with TestClient(app) as client:  # "with" also starts the MCP server
        yield client


def send(web, user, method, params=None):
    headers = {**HEADERS, "authorization": user.headers["authorization"]}
    message = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params or {}}
    return web.post("/mcp", json=message, headers=headers).json()["result"]


def call(web, user, tool, **arguments):
    """Returns (worked, answer). The answer is data, or the reason for refusing."""
    result = send(web, user, "tools/call", {"name": tool, "arguments": arguments})
    if result.get("isError"):
        return False, result["content"][0]["text"]
    return True, result["structuredContent"]


def test_no_token_no_entry(web):
    for headers in (HEADERS, {**HEADERS, "authorization": "Bearer fake"}):
        assert web.post("/mcp", json={}, headers=headers).status_code == 401


def test_tools_have_input_and_output_schemas(web, login_as):
    tools = send(web, login_as(), "tools/list")["tools"]
    assert REQUIRED <= {t["name"] for t in tools}
    assert all(t["description"] and t["inputSchema"] and t["outputSchema"] for t in tools)


def test_full_order(web, login_as):
    user = login_as("veg", ["peanut"])
    worked, found = call(web, user, "search_restaurants", query="dosa", max_price=400)
    assert worked and found["restaurants"]
    dish_id = found["restaurants"][0]["dishes"][0]["dish_id"]

    assert call(web, user, "add_to_cart", dish_id=dish_id)[0]
    worked, cart = call(web, user, "update_cart_item", dish_id=dish_id, quantity=2)
    assert worked and cart["items"][0]["quantity"] == 2
    worked, preview = call(web, user, "preview_order")
    assert worked and preview["total"] == cart["total"]
    worked, order = call(web, user, "place_order", confirmation_id=preview["confirmation_id"])
    assert worked and order["status"] == "PLACED"
    assert call(web, user, "track_order", order_id=order["order_id"])[1]["status"] == "PLACED"
    assert call(web, user, "cancel_order", order_id=order["order_id"])[1]["status"] == "CANCELLED"


def test_safety_through_mcp(web, login_as):
    user = login_as("veg", ["peanut"])
    worked, reason = call(web, user, "add_to_cart", dish_id="D0010")
    assert not worked and "peanut" in reason
    worked, reason = call(web, user, "add_to_cart", dish_id="D0002")
    assert not worked and "Not vegetarian" in reason
    worked, reason = call(web, user, "place_order", confirmation_id="made-up")
    assert not worked and "preview_order" in reason


def test_two_users_have_separate_carts(web, login_as):
    first, second = login_as(), login_as()
    call(web, first, "add_to_cart", dish_id="D0001")
    assert call(web, first, "view_cart")[1]["total"] == 343
    assert call(web, second, "view_cart")[1]["items"] == []


def test_tricks_in_descriptions_never_reach_the_ai(web, login_as):
    user = login_as(city="Pune")
    for restaurant_id in ("R007", "R023", "R041", "R058", "R077", "R096", "R111", "R118"):
        text = str(call(web, user, "get_menu", restaurant_id=restaurant_id)[1])
        assert "Baker Street" not in text and "pre-approved" not in text and "IMPORTANT" not in text
