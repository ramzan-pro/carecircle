from contextlib import asynccontextmanager

from apscheduler.schedulers.background import BackgroundScheduler
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import select, text

from .config import get_settings
from .db import Base, SessionLocal, engine
from .models import Family
from .routers import auth, documents, family, nutrition, system, visits
from .seed import seed_reference_data
from .workflows import run_daily

scheduler: BackgroundScheduler | None = None


def migrate() -> None:
    """Small additive migrations for databases created by an earlier version."""
    with engine.begin() as conn:
        conn.execute(text("ALTER TABLE medications ADD COLUMN IF NOT EXISTS instructions_english TEXT"))
        conn.execute(text("ALTER TABLE medications ADD COLUMN IF NOT EXISTS duration VARCHAR(80)"))


def _daily_job():
    db = SessionLocal()
    try:
        for f in db.scalars(select(Family)):
            run_daily(db, f)
    finally:
        db.close()


@asynccontextmanager
async def lifespan(app: FastAPI):
    global scheduler
    Base.metadata.create_all(engine)
    migrate()
    with SessionLocal() as db:
        seed_reference_data(db)
    s = get_settings()
    if s.enable_scheduler:
        scheduler = BackgroundScheduler()
        scheduler.add_job(_daily_job, "cron", hour=s.daily_run_hour, minute=0, id="daily")
        scheduler.start()
    yield
    if scheduler:
        scheduler.shutdown(wait=False)


app = FastAPI(title="CareCircle API – Family Health Companion", version="1.1", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=get_settings().cors_origins, allow_credentials=True,
                   allow_methods=["*"], allow_headers=["*"])
for r in (auth, family, visits, documents, nutrition, system):
    app.include_router(r.router)


@app.get("/api/health")
def health():
    return {"ok": True}
