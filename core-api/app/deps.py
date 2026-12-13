from functools import lru_cache
from pathlib import Path

from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.account_store import AccountStore
from app.agent_client import AgentClient
from app.audio_store import AudioStore
from app.auth import read_token
from app.db import make_engine
from app.db_store import DbPlanStore


@lru_cache
def get_engine():
    return make_engine()  # one connection pool for the whole app


@lru_cache
def get_store():
    return DbPlanStore(get_engine())


@lru_cache
def get_accounts():
    return AccountStore(get_engine())


@lru_cache
def get_agent():
    return AgentClient()  # AGENT_URL and AGENT_SERVICE_KEY from .env


@lru_cache
def get_audio():
    return AudioStore(Path("audio"))


bearer = HTTPBearer(auto_error=False)


def current_parent(
    creds: HTTPAuthorizationCredentials | None = Depends(bearer),
    accounts=Depends(get_accounts),
) -> dict:
    """Any endpoint that adds this needs a valid login token."""
    parent_id = read_token(creds.credentials) if creds else None
    parent = accounts.get(parent_id) if parent_id else None
    if parent is None:
        raise HTTPException(status_code=401, detail="Please log in",
                            headers={"WWW-Authenticate": "Bearer"})
    return parent