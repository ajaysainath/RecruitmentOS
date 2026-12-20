from dataclasses import dataclass

from bson import ObjectId
from bson.errors import InvalidId
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pymongo.database import Database

from app.core.security import decode_token
from app.db import get_db

_bearer = HTTPBearer(auto_error=False)

_UNAUTHORIZED = HTTPException(
    status_code=status.HTTP_401_UNAUTHORIZED,
    detail="Not authenticated",
    headers={"WWW-Authenticate": "Bearer"},
)

ROLE_RANK = {"viewer": 0, "recruiter": 1, "admin": 2, "owner": 3}


@dataclass(frozen=True)
class OrgContext:
    """Who is making the request, in which organization, and with which role."""

    user_id: str
    org_id: str
    role: str


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
    db: Database = Depends(get_db),
) -> dict:
    if credentials is None:
        raise _UNAUTHORIZED
    user_id = decode_token(credentials.credentials, "access")
    if user_id is None:
        raise _UNAUTHORIZED
    try:
        user = db.users.find_one({"_id": ObjectId(user_id)})
    except InvalidId:
        raise _UNAUTHORIZED
    if user is None:
        raise _UNAUTHORIZED
    return user


def get_org_context(user: dict = Depends(get_current_user)) -> OrgContext:
    memberships = user.get("memberships") or []
    if not memberships:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "You do not belong to an organization")
    membership = memberships[0]
    return OrgContext(user_id=str(user["_id"]), org_id=membership["org_id"], role=membership["role"])


def require_role(minimum: str):
    """Dependency factory: allow only users whose role is at least `minimum`."""

    def dependency(ctx: OrgContext = Depends(get_org_context)) -> OrgContext:
        if ROLE_RANK.get(ctx.role, -1) < ROLE_RANK[minimum]:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "You do not have permission to do this")
        return ctx

    return dependency