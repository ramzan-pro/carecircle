"""Notifications, preferences, agent execution log, audit log, dashboard, scheduler trigger, LLM status."""
from datetime import date, datetime, timedelta, timezone

from fastapi import APIRouter, BackgroundTasks, Depends, Header, HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..agents.notification import CATEGORIES, preferences
from ..config import get_settings
from .. import jobs
from ..db import get_db
from ..llm import ping
from ..models import (AgentRun, AuditLog, DoctorVisit, Family, FamilyMember, HealthNotification, MealPlan, MedicalDocument,
                      NutritionRecommendation, User, VisitBrief)
from ..ratelimit import ai_limit
from ..security import audit, current_user
from ..workflows import run_daily
from .common import to_dict

router = APIRouter(prefix="/api", tags=["system"])


@router.get("/notifications")
def notifications(user: User = Depends(current_user), db: Session = Depends(get_db)):
    q = select(HealthNotification).where(HealthNotification.family_id == user.family_id)
    return [to_dict(n) for n in db.scalars(q.order_by(HealthNotification.created_at.desc()).limit(100))]


@router.post("/notifications/{nid}/read")
def mark_read(nid: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    n = db.get(HealthNotification, nid)
    if n and n.family_id == user.family_id:
        n.read = True
        db.commit()
    return {"ok": True}


@router.post("/notifications/read-all")
def read_all(user: User = Depends(current_user), db: Session = Depends(get_db)):
    for n in db.scalars(select(HealthNotification).where(HealthNotification.family_id == user.family_id,
                                                         HealthNotification.read.is_(False))):
        n.read = True
    db.commit()
    return {"ok": True}


@router.get("/notification-preferences")
def get_prefs(user: User = Depends(current_user), db: Session = Depends(get_db)):
    prefs = preferences(db, user.family_id)
    db.commit()
    return [{**to_dict(p), "label": CATEGORIES[c]} for c, p in prefs.items() if c in CATEGORIES]


@router.put("/notification-preferences")
def set_prefs(body: list[dict], user: User = Depends(current_user), db: Session = Depends(get_db)):
    prefs = preferences(db, user.family_id)
    for item in body:
        p = prefs.get(item.get("category"))
        if p:
            for k in ("enabled", "in_app", "email"):
                if k in item:
                    setattr(p, k, bool(item[k]))
    audit(db, user, "update", "notification_preferences", None)
    db.commit()
    return {"ok": True}


@router.get("/agent-runs")
def agent_runs(workflow_run: str | None = None, user: User = Depends(current_user), db: Session = Depends(get_db)):
    q = select(AgentRun).where(AgentRun.family_id == user.family_id)
    if workflow_run:
        q = q.where(AgentRun.workflow_run == workflow_run)
        return [to_dict(r) for r in db.scalars(q.order_by(AgentRun.id))]
    rows = list(db.scalars(q.order_by(AgentRun.id.desc()).limit(400)))
    groups: dict[str, dict] = {}
    for r in rows:
        g = groups.setdefault(r.workflow_run, {"workflow_run": r.workflow_run, "workflow": r.workflow, "started_at": None,
                                               "agents": [], "status": "succeeded", "tokens": 0, "latency_ms": 0,
                                               "models": set()})
        g["agents"].append(r.agent)
        g["tokens"] += r.tokens_in + r.tokens_out
        g["latency_ms"] += r.latency_ms if r.agent != "orchestrator" else 0
        if r.model:
            g["models"].add(r.model)
        g["started_at"] = r.started_at.isoformat()
        if r.status == "failed":
            g["status"] = "had failures"
    out = []
    for g in groups.values():
        g["models"] = sorted(g["models"])
        g["agents"] = list(dict.fromkeys(reversed(g["agents"])))
        out.append(g)
    return out[:60]


@router.get("/audit-logs")
def audit_logs(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return [to_dict(a) for a in db.scalars(select(AuditLog).where(AuditLog.family_id == user.family_id)
                                           .order_by(AuditLog.id.desc()).limit(200))]


@router.get("/dashboard")
def dashboard(user: User = Depends(current_user), db: Session = Depends(get_db)):
    fid = user.family_id
    now = datetime.now(timezone.utc)
    upcoming = list(db.scalars(select(DoctorVisit).where(DoctorVisit.family_id == fid, DoctorVisit.status == "upcoming",
                                                         DoctorVisit.visit_date >= now - timedelta(hours=6))
                               .order_by(DoctorVisit.visit_date).limit(5)))
    members = {m.id: m.full_name for m in db.scalars(select(FamilyMember).where(FamilyMember.family_id == fid))}
    pending = db.scalar(select(func.count()).select_from(MedicalDocument).where(MedicalDocument.family_id == fid,
                                                                                 MedicalDocument.status == "needs_review"))
    unread = db.scalar(select(func.count()).select_from(HealthNotification).where(HealthNotification.family_id == fid,
                                                                                   HealthNotification.read.is_(False)))
    recs = db.scalar(select(func.count()).select_from(NutritionRecommendation).where(
        NutritionRecommendation.family_id == fid, NutritionRecommendation.status == "active"))
    menu = db.scalar(select(MealPlan).where(MealPlan.family_id == fid, MealPlan.status == "active").order_by(MealPlan.id.desc()))
    briefs = {b.visit_id: b.id for b in db.scalars(select(VisitBrief).where(VisitBrief.family_id == fid))}
    runs = db.scalar(select(func.count(func.distinct(AgentRun.workflow_run))).where(AgentRun.family_id == fid))
    return {
        "members": len(members), "pending_reviews": pending, "unread_notifications": unread, "active_recommendations": recs,
        "workflow_runs": runs, "menu_week": menu.week_start.isoformat() if menu else None,
        "upcoming": [{"id": v.id, "member": members.get(v.member_id), "member_id": v.member_id,
                      "date": v.visit_date.isoformat(), "doctor": v.doctor_name,
                      "specialty": v.specialty.name if v.specialty else None, "brief_id": briefs.get(v.id)} for v in upcoming],
    }


@router.post("/workflows/daily/run")
def run_daily_now(background: BackgroundTasks, user: User = Depends(ai_limit)):
    """Run today's daily workflow for this family now (for demos), in the background."""
    fid = user.family_id
    return jobs.start(background, fid, "daily", lambda s: run_daily(s, s.get(Family, fid)))


@router.get("/jobs/{job_id}")
def job_status(job_id: str, user: User = Depends(current_user)):
    j = jobs.get(job_id, user.family_id)
    if j is None:
        raise HTTPException(404, "Job not found")
    return j


@router.api_route("/cron/daily", methods=["GET", "POST"])
def cron_daily(x_cron_secret: str = Header(default=""), authorization: str = Header(default="")):
    """Scheduler entry point. Vercel Cron calls it with `Authorization: Bearer <CRON_SECRET>`;
    other schedulers can send the `X-Cron-Secret` header."""
    import hmac

    from ..main import run_daily_all
    secret = get_settings().cron_secret
    given = x_cron_secret or (authorization[7:] if authorization.lower().startswith("bearer ") else "")
    if not secret or secret == "change-me-in-env" or not hmac.compare_digest(given, secret):
        raise HTTPException(403, "Forbidden")
    return {"workflow_runs": run_daily_all()}


@router.get("/system/llm")
def llm_status(user: User = Depends(ai_limit)):
    return ping()


@router.get("/system/config")
def public_config(user: User = Depends(current_user)):
    s = get_settings()
    return {"ai_provider": s.ai_provider, "ai_gateway_configured": bool(s.ai_base_url), "llm_enabled": s.llm_enabled,
            "models": {a: s.model_for(a) for a in ("orchestrator", "document", "visit_summary", "nutrition",
                                                   "preventive_care", "weather", "notification")},
            "fallback_model": s.fallback_model, "storage_provider": s.storage_provider,
            "weather_provider": s.weather_provider, "notification_provider": s.notification_provider,
            "features": {"weather": s.enable_weather_agent, "nutrition": s.enable_nutrition_agent,
                         "proactive_notifications": s.enable_proactive_notifications,
                         "visit_summary": s.enable_visit_summary_agent, "weekly_menu": s.enable_weekly_meal_menu},
            "visit_brief_lead_hours": s.visit_brief_lead_hours, "today": date.today().isoformat()}
