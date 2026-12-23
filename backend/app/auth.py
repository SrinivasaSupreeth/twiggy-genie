"""Passwords, tokens, and finding out who is calling."""
import os
from datetime import datetime, timedelta, timezone

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from .database import SessionLocal
from .models import User

SECRET = os.getenv("JWT_SECRET", "")
if len(SECRET) < 32:
    raise RuntimeError("JWT_SECRET is missing or too short. Add it to your .env file.")

TOKEN_LIFE = timedelta(days=7)
hasher = PasswordHasher()


def hash_password(password):
    """Scramble the password. It cannot be turned back."""
    return hasher.hash(password)


def password_matches(password, saved_hash):
    try:
        return hasher.verify(saved_hash, password)
    except (VerificationError, InvalidHashError):
        return False


def make_token(user_id):
    """A signed pass that says who the user is and when it expires."""
    data = {"sub": user_id, "exp": datetime.now(timezone.utc) + TOKEN_LIFE}
    return jwt.encode(data, SECRET, algorithm="HS256")


def user_id_from_token(token):
    """Return the user id, or None if the token is fake, changed or expired."""
    try:
        data = jwt.decode(token, SECRET, algorithms=["HS256"], options={"require": ["sub", "exp"]})
        return data["sub"]
    except jwt.InvalidTokenError:
        return None


def get_session():
    with SessionLocal() as session:
        yield session


def current_user(
    pass_: HTTPAuthorizationCredentials | None = Depends(HTTPBearer(auto_error=False)),
    session=Depends(get_session),
):
    """Used by every private endpoint. No valid token means no entry."""
    user_id = user_id_from_token(pass_.credentials) if pass_ else None
    user = session.get(User, user_id) if user_id else None
    if user is None:
        raise HTTPException(401, "Please log in again", {"WWW-Authenticate": "Bearer"})
    return user
