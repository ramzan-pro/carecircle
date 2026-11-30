from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..agents.notification import preferences
from ..config import get_settings
from ..db import get_db
from ..ratelimit import auth_limit
from ..models import Family, User
from ..security import audit, create_token, current_user, hash_password, verify_password
from .common import to_dict

router = APIRouter(prefix="/api/auth", tags=["auth"])


class Register(BaseModel):
    family_name: str = Field(min_length=1, max_length=200)
    full_name: str = Field(min_length=1, max_length=200)
    email: str = Field(pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$", max_length=200)
    password: str = Field(min_length=8, max_length=200)


class Login(BaseModel):
    email: str = Field(pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$", max_length=200)
    password: str


def _session(user: User, family: Family) -> dict:
    return {"token": create_token(user), "user": {"id": user.id, "email": user.email, "full_name": user.full_name},
            "family": to_dict(family)}


@router.post("/register", dependencies=[Depends(auth_limit)])
def register(body: Register, db: Session = Depends(get_db)):
    if not get_settings().allow_registration:
        raise HTTPException(403, "New sign-ups are closed. Use “Try the demo” instead.")
    if db.scalar(select(User).where(User.email == body.email.lower())):
        raise HTTPException(409, "An account with this email already exists")
    fam = Family(name=body.family_name, notification_email=body.email.lower())
    db.add(fam)
    db.flush()
    user = User(email=body.email.lower(), password_hash=hash_password(body.password), full_name=body.full_name, family_id=fam.id)
    db.add(user)
    db.flush()
    preferences(db, fam.id)
    audit(db, user, "register", "family", fam.id)
    db.commit()
    return _session(user, fam)


@router.post("/demo", dependencies=[Depends(auth_limit)])
def demo(db: Session = Depends(get_db)):
    """One-click demo: a private copy of the synthetic Khan family for this visitor (deleted after the TTL)."""
    import uuid

    from ..seed import VISITOR_DEMO_DOMAIN, cleanup_visitor_demos, seed_demo
    s = get_settings()
    if not s.demo_login_enabled:
        raise HTTPException(403, "The demo is switched off.")
    cleanup_visitor_demos(db, s.demo_family_ttl_hours)
    user = seed_demo(db, email=f"visitor-{uuid.uuid4().hex[:12]}{VISITOR_DEMO_DOMAIN}", password=None, quiet=True)
    audit(db, user, "demo_login", "family", user.family_id)
    db.commit()
    return _session(user, db.get(Family, user.family_id))


@router.post("/login", dependencies=[Depends(auth_limit)])
def login(body: Login, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.email == body.email.lower()))
    if not user or not verify_password(body.password, user.password_hash):
        raise HTTPException(401, "Wrong email or password")
    audit(db, user, "login", "user", user.id)
    db.commit()
    return _session(user, db.get(Family, user.family_id))


@router.get("/me")
def me(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return {"user": {"id": user.id, "email": user.email, "full_name": user.full_name},
            "family": to_dict(db.get(Family, user.family_id))}
