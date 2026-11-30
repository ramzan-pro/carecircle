"""Small in-memory rate limiter (sliding window). Protects the public site from abuse and runaway AI costs.

Single-instance deployments only; behind several instances use a shared store (e.g. Redis) instead.
"""
import threading
import time
from collections import deque

from fastapi import Depends, HTTPException, Request

from .config import get_settings
from .models import User
from .security import current_user

_lock = threading.Lock()
_hits: dict[str, deque] = {}


def check(key: str, limit: int, window_seconds: int) -> None:
    if limit <= 0:
        return
    now = time.monotonic()
    with _lock:
        q = _hits.setdefault(key, deque())
        while q and now - q[0] > window_seconds:
            q.popleft()
        if len(q) >= limit:
            retry = int(window_seconds - (now - q[0])) + 1
            raise HTTPException(429, f"Too many requests. Please try again in {retry} seconds.",
                                headers={"Retry-After": str(retry)})
        q.append(now)


def client_ip(request: Request) -> str:
    fwd = request.headers.get("x-forwarded-for")
    return (fwd.split(",")[0].strip() if fwd else (request.client.host if request.client else "unknown"))


def ai_limit(user: User = Depends(current_user)) -> User:
    """Limit AI-heavy actions per family per hour (RATE_LIMIT_AI_PER_HOUR)."""
    check(f"ai:{user.family_id}", get_settings().rate_limit_ai_per_hour, 3600)
    return user


def auth_limit(request: Request) -> None:
    """Limit sign-in / sign-up attempts per IP (RATE_LIMIT_AUTH_PER_MINUTE)."""
    check(f"auth:{client_ip(request)}", get_settings().rate_limit_auth_per_minute, 60)


def reset() -> None:
    with _lock:
        _hits.clear()
