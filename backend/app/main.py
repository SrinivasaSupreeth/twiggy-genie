"""The Twiggy API. Run from the backend folder:  uvicorn app.main:app --reload"""
import asyncio
import json
import uuid
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.security import HTTPBearer
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from starlette.routing import Route

from . import genie, moment, shop
from .auth import current_user, get_session, hash_password, make_token, password_matches
from .database import SessionLocal
from .mcp_server import mcp, mcp_app
from .models import Chat, User, create_tables
from .profile import Profile, languages_in


@asynccontextmanager
async def lifespan(app):
    """Before the first visitor: make any missing tables and columns, then start the MCP server."""
    await run_in_threadpool(create_tables)
    async with mcp.session_manager.run():
        yield


app = FastAPI(title="Twiggy Genie", lifespan=lifespan)
app.router.routes.append(Route("/mcp", endpoint=mcp_app))
# Let web pages on other addresses call us. Safe, because we use tokens and not cookies.
app.add_middleware(
    CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"],
    expose_headers=["Mcp-Session-Id"],
)


class SignUp(Profile):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)


class Login(BaseModel):
    email: EmailStr
    password: str = Field(max_length=128)


def show(user):
    """What we send back. The password hash is never included."""
    return {
        "id": user.id, "email": user.email, "diet": user.diet, "allergens": user.allergens,
        "city": user.city, "address": user.address, "budget": user.budget,
        "language": user.language, "languages": languages_in(user.city),
        "lat": user.lat, "lng": user.lng,  # the city centre, for the weather
    }


@app.get("/health")
def health():
    return {"ok": True}


@app.post("/api/signup", status_code=201)
def signup(body: SignUp, session=Depends(get_session)):
    user = User(
        email=body.email.lower(),
        password_hash=hash_password(body.password),
        **body.as_columns(),
    )
    session.add(user)
    try:
        session.commit()
    except IntegrityError:
        raise HTTPException(409, "This email is already registered")
    return {"token": make_token(user.id), "user": show(user)}


@app.post("/api/login")
def login(body: Login, session=Depends(get_session)):
    user = session.scalar(select(User).where(User.email == body.email.lower()))
    # Same message for both cases, so nobody can find out which emails exist.
    if user is None or not password_matches(body.password, user.password_hash):
        raise HTTPException(401, "Wrong email or password")
    return {"token": make_token(user.id), "user": show(user)}


@app.get("/api/me")
def get_profile(user=Depends(current_user)):
    return show(user)


@app.put("/api/me")
def update_profile(body: Profile, user=Depends(current_user), session=Depends(get_session)):
    for column, value in body.as_columns().items():
        setattr(user, column, value)
    session.commit()
    return show(user)


@app.post("/api/eval/token")
def eval_token(body: Profile, session=Depends(get_session)):
    """For the organisers' automated tests: a fresh user for every call."""
    user = User(
        email=f"eval-{uuid.uuid4()}@twiggy.invalid",
        password_hash="no-password",  # nobody can log in to this account with a password
        **body.as_columns(),
    )
    session.add(user)
    session.commit()
    return {"token": make_token(user.id)}


# ---------- Food, cart and orders. The rules are in shop.py ----------

@app.exception_handler(shop.ShopError)
def refused(request, error):
    return JSONResponse({"detail": str(error)}, status_code=400)


class CartItemIn(BaseModel):
    dish_id: str
    quantity: int = 1
    replace_cart: bool = False


class QuantityIn(BaseModel):
    quantity: int


class PlaceOrderIn(BaseModel):
    confirmation_id: str


@app.get("/api/restaurants")
def search(
    query: str = "", cuisine: str = "", veg_only: bool = False, max_price: int | None = None,
    min_rating: float | None = None, max_eta_minutes: int | None = None,
    min_spice: int | None = None, max_spice: int | None = None,
    user=Depends(current_user), session=Depends(get_session),
):
    return shop.search_restaurants(
        session, user, query, cuisine, veg_only, max_price, min_rating, max_eta_minutes,
        min_spice, max_spice,
    )


@app.get("/api/suggestions")
def suggestions(
    temperature: int | None = Query(None, ge=-20, le=60), raining: bool = False,
    user=Depends(current_user), session=Depends(get_session),
):
    """Dishes for this time of day and this weather."""
    weather = None if temperature is None else {"temperature": temperature, "raining": raining}
    return moment.suggest(session, user, weather)


@app.get("/api/restaurants/{restaurant_id}/menu")
def menu(restaurant_id: str, user=Depends(current_user), session=Depends(get_session)):
    return shop.get_menu(session, user, restaurant_id)


@app.get("/api/cart")
def cart(user=Depends(current_user), session=Depends(get_session)):
    return shop.view_cart(session, user)


@app.post("/api/cart/items")
def add_item(body: CartItemIn, user=Depends(current_user), session=Depends(get_session)):
    return shop.add_to_cart(session, user, body.dish_id, body.quantity, body.replace_cart)


@app.put("/api/cart/items/{dish_id}")
def change_item(
    dish_id: str, body: QuantityIn, user=Depends(current_user), session=Depends(get_session),
):
    return shop.set_quantity(session, user, dish_id, body.quantity)


@app.post("/api/orders/preview")
def preview(user=Depends(current_user), session=Depends(get_session)):
    return shop.preview_order(session, user)


@app.post("/api/orders")
def place(body: PlaceOrderIn, user=Depends(current_user), session=Depends(get_session)):
    return shop.place_order(session, user, body.confirmation_id)


@app.get("/api/orders/{order_id}")
def track(order_id: str, user=Depends(current_user), session=Depends(get_session)):
    return shop.track_order(session, user, order_id)


@app.post("/api/orders/{order_id}/cancel")
def cancel(order_id: str, user=Depends(current_user), session=Depends(get_session)):
    return shop.cancel_order(session, user, order_id)


# ---------- Genie chat ----------

class Weather(BaseModel):
    """Only two checked values, so nothing else can reach the AI this way."""
    temperature: int = Field(ge=-20, le=60)
    raining: bool


class ChatIn(BaseModel):
    message: str = Field(min_length=1, max_length=1000)
    weather: Weather | None = None


busy = set()  # users whose reply is still being written


def as_stream(events):
    """Send each event to the web page as soon as it is ready (Server-Sent Events)."""
    async def lines():
        async for event in events:
            yield f"data: {json.dumps(event, ensure_ascii=False)}\n\n"
    return StreamingResponse(
        lines(), media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@app.post("/api/chat")
async def chat(body: ChatIn, user=Depends(current_user), pass_=Depends(HTTPBearer())):
    if user.id in busy:
        raise HTTPException(409, "Genie is still answering your last message")
    busy.add(user.id)
    weather = body.weather.model_dump() if body.weather else None

    async def events():
        try:
            async for event in genie.reply(user.id, pass_.credentials, body.message, weather):
                yield event
        finally:
            busy.discard(user.id)
    return as_stream(events())


@app.get("/api/chat")
def chat_history(user=Depends(current_user)):
    return genie.history(user.id)


@app.delete("/api/chat")
def new_chat(user=Depends(current_user), session=Depends(get_session)):
    old = session.get(Chat, user.id)
    if old:
        session.delete(old)
        session.commit()
    return {"ok": True}


@app.get("/api/orders/{order_id}/live")
async def live_order(order_id: str, user=Depends(current_user)):
    """Push each new status to the page until the order is finished."""
    def check():
        with SessionLocal() as session:
            return shop.track_order(session, user, order_id)

    order = await run_in_threadpool(check)  # a wrong id is refused before the stream starts

    async def events():
        last = order
        yield last
        while last["status"] not in ("DELIVERED", "CANCELLED"):
            await asyncio.sleep(5)
            now = await run_in_threadpool(check)
            if now["status"] != last["status"]:
                yield now
            last = now
    return as_stream(events())


# ---------- The web page ----------

STATIC = Path(__file__).resolve().parents[1] / "static"
app.mount("/static", StaticFiles(directory=STATIC), name="static")


@app.get("/", include_in_schema=False)
def home():
    return FileResponse(STATIC / "index.html")
