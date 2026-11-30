"""Local auth (JWT + bcrypt) and family scoping. Swap for Supabase Auth via AUTH_PROVIDER later."""
from datetime import datetime, timedelta, timezone

import bcrypt
import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from .config import get_settings
from .db import get_db
from .models import AuditLog, FamilyMember, User

bearer = HTTPBearer(auto_error=False)


def hash_password(pw: str) -> str:
    return bcrypt.hashpw(pw.encode(), bcrypt.gensalt()).decode()


def verify_password(pw: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(pw.encode(), hashed.encode())
    except ValueError:
        return False


def create_token(user: User) -> str:
    s = get_settings()
    payload = {
        "sub": str(user.id),
        "fam": user.family_id,
        "exp": datetime.now(timezone.utc) + timedelta(minutes=s.jwt_expiry_minutes),
    }
    return jwt.encode(payload, s.jwt_secret, algorithm="HS256")


def current_user(
    creds: HTTPAuthorizationCredentials | None = Depends(bearer), db: Session = Depends(get_db)
) -> User:
    if creds is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Not signed in")
    try:
        data = jwt.decode(creds.credentials, get_settings().jwt_secret, algorithms=["HS256"])
    except jwt.PyJWTError:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Session expired, please sign in again")
    user = db.get(User, int(data["sub"]))
    if user is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Unknown user")
    return user


def get_member(db: Session, user: User, member_id: int) -> FamilyMember:
    """Fetch a member only if it belongs to the caller's family (family-level isolation)."""
    m = db.get(FamilyMember, member_id)
    if m is None or m.family_id != user.family_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Family member not found")
    return m


def owned(obj, user: User, what: str = "Record"):
    if obj is None or getattr(obj, "family_id", None) != user.family_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"{what} not found")
    return obj


def audit(db: Session, user: User | None, action: str, entity: str, entity_id=None, detail: dict | None = None,
          family_id: int | None = None) -> None:
    db.add(AuditLog(
        family_id=family_id if family_id is not None else (user.family_id if user else None),
        user_id=user.id if user else None,
        action=action, entity=entity,
        entity_id=str(entity_id) if entity_id is not None else None,
        detail=detail,
    ))
