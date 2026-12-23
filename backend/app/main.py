"""The Twiggy API. Run from the backend folder:  uvicorn app.main:app --reload"""
import uuid

from fastapi import Depends, FastAPI, HTTPException
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from .auth import current_user, get_session, hash_password, make_token, password_matches
from .models import User
from .profile import Profile

app = FastAPI(title="Twiggy Genie")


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
