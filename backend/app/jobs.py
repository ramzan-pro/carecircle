"""Jobs for long agent workflows (discussion points, weekly menu, daily run).

The browser starts a job and polls GET /api/jobs/{id}. Jobs are stored in the database, so any backend
instance can answer the poll.

- server mode (Docker / Render / local): the work runs after the response (background task), so each
  request stays short.
- serverless mode (Vercel): a function is frozen after it responds, so the work runs inside the request
  and the job is already finished when the id is returned.
"""
from __future__ import annotations

import uuid
from collections.abc import Callable
from datetime import datetime, timedelta, timezone

from fastapi import BackgroundTasks
from sqlalchemy import delete
from sqlalchemy.orm import Session

from .config import get_settings
from .db import SessionLocal
from .models import Job

_TTL = timedelta(hours=6)


def start(background: BackgroundTasks, family_id: int, kind: str, fn: Callable[[Session], dict],
          ok: Callable[[dict], str | None] = lambda r: None) -> dict:
    """Run fn(db). `ok(result)` returns an error message if the result is not usable."""
    job_id = uuid.uuid4().hex
    with SessionLocal() as db:
        db.execute(delete(Job).where(Job.created_at < datetime.now(timezone.utc) - _TTL))
        db.add(Job(id=job_id, family_id=family_id, kind=kind, status="running"))
        db.commit()
    if get_settings().serverless:
        _run(job_id, fn, ok)
        with SessionLocal() as db:
            j = db.get(Job, job_id)
            return {"job_id": job_id, "status": j.status if j else "failed"}
    background.add_task(_run, job_id, fn, ok)
    return {"job_id": job_id, "status": "running"}


def _run(job_id: str, fn: Callable[[Session], dict], ok: Callable[[dict], str | None]) -> None:
    db = SessionLocal()
    status, result, error = "failed", None, None
    try:
        result = fn(db)
        error = ok(result)
        status = "failed" if error else "done"
    except Exception as e:  # reported to the browser; details stay in the server log
        db.rollback()
        error = f"{type(e).__name__}: {str(e)[:300]}"
    finally:
        db.close()
    with SessionLocal() as s:
        j = s.get(Job, job_id)
        if j:
            j.status, j.result, j.error = status, _jsonable(result), error
            j.finished_at = datetime.now(timezone.utc)
            s.commit()


def get(job_id: str, family_id: int) -> dict | None:
    with SessionLocal() as db:
        j = db.get(Job, job_id)
        if not j or j.family_id != family_id:
            return None
        return {"id": j.id, "kind": j.kind, "status": j.status, "result": j.result, "error": j.error}


def _jsonable(v):
    if isinstance(v, dict):
        return {str(k): _jsonable(x) for k, x in v.items()}
    if isinstance(v, (list, tuple)):
        return [_jsonable(x) for x in v]
    if isinstance(v, (str, int, float, bool)) or v is None:
        return v
    return str(v)
