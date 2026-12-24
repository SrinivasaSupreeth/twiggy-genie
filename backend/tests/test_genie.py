"""Tests the rules around the AI, using a pretend AI. No API key is needed."""
import asyncio
import json
import time
from types import SimpleNamespace as Fake

import pytest

from app import genie


@pytest.mark.parametrize("text", ["yes", "Yes!", "ok go ahead", "haan kar do", "yes, place it", "theek hai"])
def test_clear_yes(text):
    assert genie.is_yes(text)


@pytest.mark.parametrize("text", [
    "no", "yes but make it two", "wait", "ok?", "is it spicy", "don't place it", "yes add a dessert",
    "order something nice", "ok but without onion", "nahi", "",
])
def test_not_a_yes(text):
    assert not genie.is_yes(text)


def talk(monkeypatch, user_id, text, tool_calls, asked_for={}, found={}):
    """Send one message. The pretend AI asks for these tools one by one, whatever the user said.

    Returns the tools that really reached the MCP server.
    """
    reached, plan = [], list(tool_calls)

    async def pretend_ai(llm, system, messages, tools, usage, deadline):
        call = {"id": str(len(messages)), "type": "function", "function": {"name": plan[0], "arguments": json.dumps(asked_for)}} if plan else None
        yield "message", {"role": "assistant", "content": "" if plan else "Done", **({"tool_calls": [call]} if plan else {})}
        plan[:1] = []

    class PretendMCP:
        def __init__(self, *_): pass
        async def __aenter__(self): return self
        async def __aexit__(self, *_): pass
        async def list_tools(self): return Fake(tools=[])
        async def call_tool(self, name, arguments):
            reached.append((name, arguments))
            result = {"confirmation_id": "real-id" if name == "preview_order" else None, **found}
            return Fake(is_error=False, structured_content=result)

    monkeypatch.setattr(genie, "ask_llm", pretend_ai)
    monkeypatch.setattr(genie, "Client", PretendMCP)

    async def listen():
        return [event async for event in genie.reply(user_id, "token", text)]
    events = asyncio.run(listen())
    assert not [e for e in events if e["type"] == "error"]
    return reached


def test_ai_cannot_order_without_a_yes(monkeypatch, login_as):
    user_id = login_as().user_id
    # the AI tries to preview and order in one go
    reached = talk(monkeypatch, user_id, "get me a dosa", ["preview_order", "place_order"])
    assert [name for name, _ in reached] == ["preview_order"]
    # the user asks for a change, but the AI tries to order anyway
    assert talk(monkeypatch, user_id, "yes but make it two", ["place_order"]) == []
    # that preview is now gone, so even a later "yes" cannot use it
    assert talk(monkeypatch, user_id, "yes", ["place_order"]) == []


def test_yes_right_after_the_preview_orders_once(monkeypatch, login_as):
    user_id = login_as().user_id
    talk(monkeypatch, user_id, "get me a dosa", ["preview_order"])
    reached = talk(monkeypatch, user_id, "yes", ["place_order", "place_order"])
    assert reached == [("place_order", {"confirmation_id": "real-id"})]  # once, with the id the code kept


def test_cart_change_cancels_the_preview(monkeypatch, login_as):
    user_id = login_as().user_id
    talk(monkeypatch, user_id, "get me a dosa", ["preview_order", "add_to_cart"])
    assert talk(monkeypatch, user_id, "yes", ["place_order"]) == []


def test_slow_model_is_skipped_and_then_left_alone(monkeypatch):
    asked = []

    class PretendLLM:
        def __init__(self): self.chat = Fake(completions=self)
        async def create(self, model, **_):
            asked.append(model)
            if model == "slow":
                await asyncio.sleep(5)
            async def words(): yield "first"
            return words()

    monkeypatch.setattr(genie, "MODELS", ["slow", "fast"])
    monkeypatch.setattr(genie, "FIRST_ANSWER_LIMIT", 0.1)
    monkeypatch.setattr(genie, "resting", {})

    async def ask_twice():
        for _ in range(2):
            model, _, _ = await genie.open_stream(PretendLLM(), "", [], [], time.monotonic() + 5)
            assert model == "fast"
    asyncio.run(ask_twice())
    assert asked == ["slow", "fast", "fast"]  # the second time, "slow" is not even tried


def test_chat_is_private_and_can_be_cleared(monkeypatch, login_as):
    first, second = login_as(), login_as()
    talk(monkeypatch, first.user_id, "hello", [])
    assert [m["text"] for m in first.get("/api/chat").json()["messages"]] == ["hello", "Done"]
    assert second.get("/api/chat").json()["messages"] == []
    first.delete("/api/chat")
    assert first.get("/api/chat").json()["messages"] == []


@pytest.mark.parametrize("text", ["हाँ", "जी हाँ", "అవును", "సరే", "ಹೌದು", "ஆம்", "சரி", "होय", "ਹਾਂ ਜੀ", "avunu"])
def test_yes_in_indian_languages(text):
    assert genie.is_yes(text)


@pytest.mark.parametrize("text", [
    "नहीं", "हाँ लेकिन दो", "వద్దు", "సరే కానీ మార్చండి", "ಬೇಡ", "வேண்டாம்", "नको", "ho sakta hai", "ok show me desserts",
])
def test_not_a_yes_in_indian_languages(text):
    assert not genie.is_yes(text)


def test_genie_is_told_the_chosen_language(login_as):
    user = login_as(city="Hyderabad")
    assert "Always reply in English" in genie.load(user.user_id)[0]
    me = user.get("/api/me").json()
    assert me["languages"] == ["English", "Hindi", "Hinglish", "Telugu"]
    user.put("/api/me", json={**me, "language": "Telugu"})
    assert "Always reply in Telugu" in genie.load(user.user_id)[0]
    # Telugu is not offered in Pune, so it goes back to English
    assert user.put("/api/me", json={**me, "language": "Telugu", "city": "Pune"}).json()["language"] == "English"


def test_a_missing_restaurant_is_never_swapped_silently(monkeypatch, login_as):
    user_id = login_as().user_id
    nothing = {"restaurants": [], "note": "No dish or restaurant called 'Spice House 7' in Bengaluru."}
    # the AI searches for the name, finds nothing, and tries to add something else
    reached = talk(monkeypatch, user_id, "order from spice house 7", ["search_restaurants", "add_to_cart"],
                   asked_for={"query": "Spice House 7"}, found=nothing)
    assert [name for name, _ in reached] == ["search_restaurants"]
    # after Genie explained it, the user may choose something
    reached = talk(monkeypatch, user_id, "the first one, please", ["add_to_cart"])
    assert [name for name, _ in reached] == ["add_to_cart"]


def test_a_search_word_the_user_did_not_type_blocks_nothing():
    nothing = {"note": "No dish or restaurant called 'curry leaf rice' in Pune."}
    assert genie.missing_name({"query": "curry leaf rice"}, nothing, "something with rice") is None
    assert genie.missing_name({"cuisine": "Desserts"}, {"note": "There are no Desserts restaurants"}, "desserts") is None
