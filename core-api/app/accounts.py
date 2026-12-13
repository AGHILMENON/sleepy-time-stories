from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, ConfigDict, EmailStr, Field

from app.auth import DUMMY_HASH, hash_password, make_token, verify_password
from app.deps import current_parent, get_accounts, get_audio

CONSENT_VERSION = "2026-12"  # change this when the privacy notice changes

router = APIRouter(tags=["accounts"])


class SignupRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    accept_privacy: bool = False


class LoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class DeleteAccountRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    password: str = Field(min_length=1, max_length=128)


def clean(email: str) -> str:
    return email.strip().lower()


@router.post("/auth/signup", status_code=201)
def signup(req: SignupRequest, accounts=Depends(get_accounts)):
    if not req.accept_privacy:
        raise HTTPException(status_code=400, detail="Please accept the privacy notice to continue")
    parent = accounts.create(clean(req.email), hash_password(req.password), CONSENT_VERSION)
    if parent is None:
        raise HTTPException(status_code=409, detail="An account with this email already exists")
    return {"token": make_token(parent["id"]), "parent": parent}


@router.post("/auth/login")
def login(req: LoginRequest, accounts=Depends(get_accounts)):
    found = accounts.find_by_email(clean(req.email))
    password_ok = verify_password(req.password, found["password_hash"] if found else DUMMY_HASH)
    if found is None or not password_ok:
        raise HTTPException(status_code=401, detail="Email or password is wrong")
    return {"token": make_token(found["id"]), "parent": accounts.get(found["id"])}


@router.get("/me")
def me(parent=Depends(current_parent)):
    return parent


@router.delete("/me", status_code=204)
def delete_me(
    req: DeleteAccountRequest,
    parent=Depends(current_parent),
    accounts=Depends(get_accounts),
    audio=Depends(get_audio),
):
    """Delete my account and ALL my data: database rows and audio files."""
    found = accounts.find_by_email(parent["email"])
    if not verify_password(req.password, found["password_hash"]):
        raise HTTPException(status_code=403, detail="Password is wrong")
    accounts.delete(parent["id"])          # parent, consents, plans, nights
    audio.delete_all(parent["id"])         # every audio file
    return Response(status_code=204)