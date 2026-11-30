import threading
from contextlib import asynccontextmanager

from apscheduler.schedulers.background import BackgroundScheduler
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import select, text

from .config import get_settings
from .db import Base, SessionLocal, engine
from .models import Family, User
from .routers import auth, documents, family, nutrition, system, visits
from .seed import VISITOR_DEMO_DOMAIN, cleanup_visitor_demos, seed_reference_data
from .workflows import run_daily

scheduler: BackgroundScheduler | None = None
_init_lock = threading.Lock()
_initialised = False


def migrate() -> None:
    """Small additive migrations for databases created by an earlier version."""
    with engine.begin() as conn:
        conn.execute(text("ALTER TABLE medications ADD COLUMN IF NOT EXISTS instructions_english TEXT"))
        conn.execute(text("ALTER TABLE medications ADD COLUMN IF NOT EXISTS duration VARCHAR(80)"))


def init_once() -> None:
    """Create tables, migrate and load reference data once per process (also on serverless cold starts)."""
    global _initialised
    if _initialised:
        return
    with _init_lock:
        if _initialised:
            return
        Base.metadata.create_all(engine)
        migrate()
        with SessionLocal() as db:
            seed_reference_data(db)
        _initialised = True


def run_daily_all() -> list[str]:
    """Daily agents for every real family. Visitor demo families are skipped and old ones removed."""
    s = get_settings()
    runs = []
    with SessionLocal() as db:
        cleanup_visitor_demos(db, s.demo_family_ttl_hours)
        visitor_families = select(User.family_id).where(User.email.like(f"%{VISITOR_DEMO_DOMAIN}"))
        for f in list(db.scalars(select(Family).where(Family.id.not_in(visitor_families)))):
            try:
                runs.append(run_daily(db, f)["workflow_run"])
            except Exception:  # one family's failure must not stop the others
                db.rollback()
    return runs


@asynccontextmanager
async def lifespan(app: FastAPI):
    global scheduler
    init_once()
    s = get_settings()
    if s.scheduler_on:
        scheduler = BackgroundScheduler()
        scheduler.add_job(run_daily_all, "cron", hour=s.daily_run_hour, minute=0, id="daily")
        scheduler.start()
    yield
    if scheduler:
        scheduler.shutdown(wait=False)


app = FastAPI(title="CareCircle API – Family Health Companion", version="1.1", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=get_settings().cors_origins, allow_credentials=True,
                   allow_methods=["*"], allow_headers=["*"])


def _startup_problem(e: Exception) -> str:
    """Plain-language reason the backend cannot start, without secrets."""
    from .llm import _scrub
    msg = _scrub(f"{type(e).__name__}: {e}")
    s = get_settings()
    db_host = s.sqlalchemy_url.split("@")[-1].split("/")[0] if "@" in s.sqlalchemy_url else ""
    if "localhost" in db_host or "127.0.0.1" in db_host:
        return "DATABASE_URL is not set on this host (it still points to a local database)."
    if any(w in msg.lower() for w in ("password authentication", "authentication failed")):
        return "The database rejected the password in DATABASE_URL (was it reset? copy the new connection string)."
    if any(w in msg.lower() for w in ("could not translate host", "name or service not known", "connection refused",
                                      "timeout", "could not connect")):
        return f"The database at {db_host or 'DATABASE_URL'} could not be reached."
    if s.sqlalchemy_url and s.sqlalchemy_url in msg:
        msg = msg.replace(s.sqlalchemy_url, "<DATABASE_URL>")
    return msg[:300]


@app.middleware("http")
async def ensure_initialised(request: Request, call_next):
    # serverless platforms may not run the lifespan hook; make sure the database is ready
    if not _initialised and request.url.path not in ("/", "/api/health"):
        try:
            init_once()
        except Exception as e:  # answer clearly instead of crashing the function
            return JSONResponse({"detail": "The server is not ready: " + _startup_problem(e)}, status_code=503)
    return await call_next(request)


for r in (auth, family, visits, documents, nutrition, system):
    app.include_router(r.router)


@app.get("/")
def root():
    return {"app": "CareCircle API – Family Health Companion", "health": "/api/health",
            "note": "This is the backend. Open the CareCircle website to use the app."}


@app.get("/api/health")
def health():
    """Liveness plus a readiness check of the database and AI configuration (no secrets in the answer)."""
    s = get_settings()
    out = {"ok": True, "mode": "serverless" if s.serverless else "server",
           "ai_configured": s.llm_enabled, "storage": s.storage}
    try:
        init_once()
        with engine.connect() as c:
            c.execute(text("SELECT 1"))
        out["database"] = "ok"
    except Exception as e:
        out.update(ok=False, database="error", problem=_startup_problem(e))
    return out
