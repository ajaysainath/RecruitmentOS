from datetime import datetime, timezone

from bson import ObjectId
from bson.errors import InvalidId
from fastapi import APIRouter, Cookie, Depends, HTTPException, Request, Response, status
from pymongo.database import Database
from pymongo.errors import DuplicateKeyError
from slowapi import Limiter
from slowapi.util import get_remote_address

from app.audit import record_audit
from app.core.config import settings
from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    hash_password,
    verify_password,
)
from app.db import get_db
from app.deps import get_current_user
from app.schemas.auth import LoginRequest, RegisterRequest, TokenResponse, UserOut

router = APIRouter(prefix="/api/auth", tags=["auth"])
limiter = Limiter(key_func=get_remote_address)

REFRESH_COOKIE = "refresh_token"
# Used so a login for an unknown email takes about as long as one for a real email.
_DUMMY_HASH = hash_password("not-a-real-password")


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _set_refresh_cookie(response: Response, user_id: str) -> None:
    response.set_cookie(
        key=REFRESH_COOKIE,
        value=create_refresh_token(user_id),
        max_age=settings.refresh_token_days * 24 * 3600,
        httponly=True,
        secure=settings.is_production,
        samesite="lax",
        path="/api/auth",
    )


def _user_out(user: dict) -> UserOut:
    return UserOut(
        id=str(user["_id"]),
        name=user["name"],
        email=user["email"],
        memberships=user["memberships"],
    )


@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
@limiter.limit("10/minute")
def register(
    request: Request,
    body: RegisterRequest,
    response: Response,
    db: Database = Depends(get_db),
) -> TokenResponse:
    email = body.email.lower()
    if db.users.find_one({"email": email}):
        raise HTTPException(status.HTTP_409_CONFLICT, "An account with this email already exists")

    org_id = db.organizations.insert_one(
        {
            "name": body.organization_name,
            "type": body.organization_type,
            "email_quota_monthly": 1000,
            "created_at": _now(),
        }
    ).inserted_id

    try:
        user_id = db.users.insert_one(
            {
                "name": body.name,
                "email": email,
                "password_hash": hash_password(body.password),
                "memberships": [{"org_id": str(org_id), "role": "owner"}],
                "created_at": _now(),
            }
        ).inserted_id
    except DuplicateKeyError:
        db.organizations.delete_one({"_id": org_id})
        raise HTTPException(status.HTTP_409_CONFLICT, "An account with this email already exists")

    record_audit(db, "auth.register", str(user_id), str(org_id), request)
    _set_refresh_cookie(response, str(user_id))
    return TokenResponse(access_token=create_access_token(str(user_id)))


@router.post("/login", response_model=TokenResponse)
@limiter.limit("10/minute")
def login(
    request: Request,
    body: LoginRequest,
    response: Response,
    db: Database = Depends(get_db),
) -> TokenResponse:
    user = db.users.find_one({"email": body.email.lower()})
    password_ok = verify_password(body.password, user["password_hash"] if user else _DUMMY_HASH)
    if user is None or not password_ok:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid email or password")

    org_id = user["memberships"][0]["org_id"] if user["memberships"] else None
    record_audit(db, "auth.login", str(user["_id"]), org_id, request)
    _set_refresh_cookie(response, str(user["_id"]))
    return TokenResponse(access_token=create_access_token(str(user["_id"])))


@router.post("/refresh", response_model=TokenResponse)
def refresh(
    response: Response,
    refresh_token: str | None = Cookie(default=None, alias=REFRESH_COOKIE),
    db: Database = Depends(get_db),
) -> TokenResponse:
    invalid = HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid refresh token")
    if refresh_token is None:
        raise invalid
    user_id = decode_token(refresh_token, "refresh")
    if user_id is None:
        raise invalid
    try:
        user = db.users.find_one({"_id": ObjectId(user_id)})
    except InvalidId:
        raise invalid
    if user is None:
        raise invalid

    _set_refresh_cookie(response, user_id)
    return TokenResponse(access_token=create_access_token(user_id))


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(response: Response) -> None:
    response.delete_cookie(REFRESH_COOKIE, path="/api/auth")


@router.get("/me", response_model=UserOut)
def me(user: dict = Depends(get_current_user)) -> UserOut:
    return _user_out(user)