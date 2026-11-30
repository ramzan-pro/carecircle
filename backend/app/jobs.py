"""Background jobs for long agent workflows (discussion points, weekly menu, daily run).

The request returns a job id at once; the browser polls GET /api/jobs/{id}. This keeps every HTTP request
short, so hosting proxies (Vercel, Render, …) never time out while Claude is working.
In-memory: fine for a single backend instance.
"""
from __future__ import annotations

import threading
import time
import uuid
from collections.abc import Callable
from typing import Any

from fastapi import BackgroundTasks
from sqlalchemy.orm import Session

from .db import SessionLocal

_lock = threading.Lock()
_jobs: dict[str, dict[str, Any]] = {}
_TTL = 3600


def start(background: BackgroundTasks, family_id: int, kind: str, fn: Callable[[Session], dict],
          ok: Callable[[dict], str | None] = lambda r: None) -> dict:
    """Run fn(db) after the response. `ok(result)` returns an error message if the result is not usable."""
    job_id = uuid.uuid4().hex
    with _lock:
        now = time.time()
        for k in [k for k, j in _jobs.items() if now - j["created"] > _TTL]:
            _jobs.pop(k, None)
        _jobs[job_id] = {"id": job_id, "family_id": family_id, "kind": kind, "status": "running",
                         "result": None, "error": None, "created": now}
    background.add_task(_run, job_id, fn, ok)
    return {"job_id": job_id, "status": "running"}


def _run(job_id: str, fn: Callable[[Session], dict], ok: Callable[[dict], str | None]) -> None:
    db = SessionLocal()
    try:
        result = fn(db)
        problem = ok(result)
        _jobs[job_id].update(status="failed" if problem else "done", result=result, error=problem)
    except Exception as e:  # reported to the browser; details stay in the server log
        db.rollback()
        _jobs[job_id].update(status="failed", error=f"{type(e).__name__}: {str(e)[:300]}")
    finally:
        db.close()


def get(job_id: str, family_id: int) -> dict | None:
    j = _jobs.get(job_id)
    if not j or j["family_id"] != family_id:
        return None
    return {k: v for k, v in j.items() if k != "family_id"}
