import os
from datetime import datetime, timedelta, timezone

import jwt
from dotenv import load_dotenv
from pwdlib import PasswordHash

load_dotenv()

ALGORITHM = "HS256"
TOKEN_DAYS = 7

password_hash = PasswordHash.recommended()  # Argon2, the current best practice


def hash_password(password: str) -> str:
    return password_hash.hash(password)


def verify_password(password: str, hashed: str) -> bool:
    return password_hash.verify(password, hashed)


# Used when an email doesn't exist, so a wrong email takes as long as a wrong password.
DUMMY_HASH = hash_password("not-a-real-password")


def _secret() -> str:
    secret = os.getenv("JWT_SECRET")
    if not secret:
        raise RuntimeError("JWT_SECRET is not set. Add it to agent-api/.env")
    return secret


def make_token(parent_id: str) -> str:
    now = datetime.now(timezone.utc)
    claims = {"sub": parent_id, "iat": now, "exp": now + timedelta(days=TOKEN_DAYS)}
    return jwt.encode(claims, _secret(), algorithm=ALGORITHM)


def read_token(token: str) -> str | None:
    """Return the parent id inside a valid token, or None if it's fake, changed or expired."""
    try:
        return jwt.decode(token, _secret(), algorithms=[ALGORITHM])["sub"]
    except jwt.InvalidTokenError:
        return None