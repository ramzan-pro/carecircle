"""Orchestrator: LangGraph workflows that coordinate the agents (PRD §6.2, §7).

Each node runs one agent inside a RunTracker, so every step (model, tool calls, tokens, latency,
errors) lands in agent_runs grouped by workflow_run. A node that fails is retried once; if it still
fails, the workflow records the error and continues on a degraded path instead of crashing.
"""
from __future__ import annotations

import time
from datetime import date, datetime, timedelta, timezone
from typing import Any, Callable, TypedDict

from langgraph.graph import END, StateGraph
from sqlalchemy import select
from sqlalchemy.orm import Session

from .agents.base import RunTracker, new_workflow_run
from .agents.document import DocumentIntelligenceAgent
from .agents.notification import NotificationAgent
from .agents.nutrition import NutritionAgent, week_start_for
from .agents.preventive import PreventiveCareAgent, weekday_name
from .agents.records import MedicalRecordsAgent, utcnow
from .agents.visit_summary import VisitSummaryAgent
from .agents.weather import WeatherAgent
from .config import get_settings
from .llm import LLMError
from .models import (DoctorVisit, ExtractedMedicalData, Family, FamilyMember, MealPlan, MealPlanItem, MedicalDocument,
                     Medication, NutritionRecommendation, Reminder, VisitBrief)
from .storage import get_storage


class WF(TypedDict, total=False):
    t0: float
    db: Any
    family_id: int
    workflow: str
    run: str
    errors: list
    data: dict


def _node(agent: str, fn: Callable[[WF, RunTracker], None], retries: int = 1):
    """Wrap an agent step: tracking, retry, degrade on failure."""
    def run(state: WF) -> WF:
        db: Session = state["db"]
        # safety: a workflow stops starting new steps once AGENT_TIMEOUT_SECONDS has passed
        limit = get_settings().agent_timeout_seconds
        if time.monotonic() - state.get("t0", time.monotonic()) > limit:
            with RunTracker(db, state["family_id"], state["workflow"], state["run"], agent, input_summary="not started") as t:
                t.tool("orchestrator.time_limit", {"seconds": limit}, "workflow time limit reached; step skipped")
                t.skip(f"skipped: workflow time limit of {limit}s reached")
            state.setdefault("errors", []).append({"agent": agent, "error": f"workflow time limit ({limit}s) reached"})
            return state
        for attempt in range(retries + 1):
            sp = db.begin_nested()
            try:
                with RunTracker(db, state["family_id"], state["workflow"], state["run"], agent,
                                input_summary=f"attempt {attempt + 1}") as t:
                    fn(state, t)
                sp.commit()
                return state
            except Exception as e:  # keep the failed run row, roll back only the step's data
                failed_run = {"agent": agent, "error": f"{type(e).__name__}: {e}"[:500], "attempt": attempt + 1}
                sp.rollback()
                with RunTracker(db, state["family_id"], state["workflow"], state["run"], agent,
                                input_summary=f"attempt {attempt + 1}") as t2:
                    t2.run.status = "failed"
                    t2.tool("orchestrator.step_failed", {}, failed_run["error"])
                t2.run.status = "failed"
                t2.run.error = failed_run["error"]
                state.setdefault("errors", []).append(failed_run)
                if not isinstance(e, (LLMError, TimeoutError, ConnectionError)):
                    break
        return state
    return run


def _orchestrator_log(state: WF, plan: list[str], note: str = "") -> None:
    with RunTracker(state["db"], state["family_id"], state["workflow"], state["run"], "orchestrator",
                    input_summary=note) as t:
        t.tool("orchestrator.plan", {"workflow": state["workflow"]}, plan)
        t.output_summary = f"planned {len(plan)} steps"


def _finish(state: WF) -> None:
    with RunTracker(state["db"], state["family_id"], state["workflow"], state["run"], "orchestrator",
                    input_summary="finish") as t:
        errs = state.get("errors", [])
        t.tool("orchestrator.complete", {}, f"{len(errs)} failed steps" if errs else "all steps succeeded")
        t.output_summary = "completed with errors" if errs else "completed"


def _start(db: Session, family_id: int, workflow: str, data: dict) -> WF:
    return {"db": db, "family_id": family_id, "workflow": workflow, "run": new_workflow_run(), "errors": [], "data": data,
            "t0": time.monotonic()}


# =============================================================================================
# 1) Document extraction  (upload → extract → needs_review)
# =============================================================================================
def run_extract_document(db: Session, doc: MedicalDocument) -> dict:
    state = _start(db, doc.family_id, "document_extraction", {"document_id": doc.id})
    _orchestrator_log(state, ["document_intelligence.extract", "await user verification"])

    def extract(s: WF, t: RunTracker):
        member = db.get(FamilyMember, doc.member_id)
        doc.status = "extracting"
        raw = get_storage().read(doc.storage_path)
        t.tool("storage.read", {"document_id": doc.id}, f"{len(raw)} bytes")
        result = DocumentIntelligenceAgent(db, t).extract(doc, raw, member)
        ext = ExtractedMedicalData(family_id=doc.family_id, document_id=doc.id, payload=result,
                                   overall_confidence=result.get("overall_confidence"), model=t.model)
        db.add(ext)
        doc.status = "needs_review"
        doc.doc_type = result.get("document_type") or doc.doc_type
        db.flush()
        s["data"]["extraction_id"] = ext.id
        t.output_summary = f"{len(result['medications'])} medicines, {len(result['lab_results'])} results; awaiting review"

    g = StateGraph(WF)
    g.add_node("extract", _node("document_intelligence", extract))
    g.set_entry_point("extract")
    g.add_edge("extract", END)
    state = g.compile().invoke(state)
    if "extraction_id" not in state["data"]:
        doc.status = "failed"
    _finish(state)
    db.commit()
    return {"workflow_run": state["run"], "errors": state["errors"], **state["data"]}


# =============================================================================================
# 2) Verification  (user-confirmed data → records → nutrition → safety → notification)
# =============================================================================================
def run_verify_document(db: Session, doc: MedicalDocument, ext: ExtractedMedicalData, verified: dict) -> dict:
    state = _start(db, doc.family_id, "document_verification", {"document_id": doc.id})
    member = db.get(FamilyMember, doc.member_id)
    family = db.get(Family, doc.family_id)
    _orchestrator_log(state, ["medical_records.store_verified", "nutrition.recommend (if new results/medicines)",
                              "preventive_care.validate", "notification.create"])

    def store(s: WF, t: RunTracker):
        created = MedicalRecordsAgent(db, t).store_verified(doc, member, verified)
        ext.verified_payload = verified
        ext.status = "verified"
        ext.verified_at = utcnow()
        s["data"]["created"] = created
        t.output_summary = f"stored {len(created['lab_results'])} results, {len(created['medications'])} medicines"

    def nutrition(s: WF, t: RunTracker):
        if not get_settings().enable_nutrition_agent:
            t.skip("Nutrition Agent disabled")
            return
        created = s["data"]["created"]
        rec = MedicalRecordsAgent(db, t)
        snap = rec.member_snapshot(member)
        n = NutritionAgent(db, t)
        recs = []
        for r in n.lab_recommendations(snap, created["lab_results"]):
            text = n.explain(snap, r["reason"], r["foods"])
            recs.append(("lab_result", f"lab_result:{r['lab_result_id']}", f"Foods for {r['test']} ({r['flag']})",
                         {**r, **text}, r["clinician_review"]))
        new_meds = [m for m in rec.active_medications(member.id) if m.id in created["medications"]]
        for g_ in n.medicine_guidance(snap, new_meds):
            if g_["status"] == "no_reference":
                recs.append(("medication", f"medication:{g_['medication_id']}", f"{g_['medicine']}: no food guidance", g_, False))
                continue
            title = f"{g_['medicine']} – {', '.join(g_['nutrients']) or g_['label']}"
            body = dict(g_)
            if g_.get("foods"):
                body.update(n.explain(snap, f"{g_['label']}: {g_['effect']}", g_["foods"]))
            recs.append(("medication", f"medication:{g_['medication_id']}:{g_['interaction_id']}", title, body, g_["clinician_review"]))
        s["data"]["recs"] = recs
        t.output_summary = f"{len(recs)} recommendations prepared"

    def validate(s: WF, t: RunTracker):
        recs = s["data"].get("recs", [])
        pc = PreventiveCareAgent(db, t)
        saved = []
        for trig, ref, title, body, clin in recs:
            if db.scalar(select(NutritionRecommendation.id).where(NutritionRecommendation.member_id == member.id,
                                                                  NutritionRecommendation.trigger_ref == ref)):
                t.tool("db.recommendation_exists", {"ref": ref}, "skipped duplicate")
                continue
            texts =[body.get("summary", ""), *body.get("meal_ideas", []), body.get("guidance", ""), body.get("message", "")]
            v = pc.validate([x for x in texts if x], f"nutrition:{ref}")
            row = NutritionRecommendation(family_id=family.id, member_id=member.id, trigger=trig, trigger_ref=ref, title=title,
                                          content=body, clinician_review=clin or v["clinician_review"], validation=v,
                                          status="active" if v["passed"] else "blocked", agent_run_id=t.run.id)
            db.add(row)
            db.flush()
            saved.append(row.id)
        s["data"]["recommendation_ids"] = saved
        t.output_summary = f"{len(saved)} recommendations validated and saved"

    def notify(s: WF, t: RunTracker):
        na = NotificationAgent(db, t)
        created = s["data"].get("created", {})
        na.notify(family, "nutrition", f"{member.full_name}'s records were updated",
                  f"{len(created.get('lab_results', []))} test result(s) and {len(created.get('medications', []))} medicine(s) were saved"
                  + (f", with {len(s['data'].get('recommendation_ids', []))} food suggestion(s)." if s["data"].get("recommendation_ids") else "."),
                  member_id=member.id, link=f"/members/{member.id}", dedupe_key=f"verify:{doc.id}", run_id=t.run.id)
        for m in db.scalars(select(Medication).where(Medication.id.in_(created.get("medications", []) or [0]))):
            for g_ in s["data"].get("recs", []):
                if g_[0] == "medication" and g_[3].get("kind") == "timing" and g_[3].get("medication_id") == m.id:
                    na.notify(family, "food_timing", f"Food timing for {m.name_as_written}", g_[3]["guidance"],
                              member_id=member.id, link=f"/members/{member.id}", dedupe_key=f"timing:{m.id}", run_id=t.run.id)
        if created.get("visit_id"):
            v = db.get(DoctorVisit, created["visit_id"])
            if v and v.follow_up_date:
                na.notify(family, "appointment", f"Follow-up date saved for {member.full_name}",
                          f"Follow-up on {v.follow_up_date.isoformat()}. We will remind you before it.",
                          member_id=member.id, link="/visits", dedupe_key=f"fu-saved:{v.id}", run_id=t.run.id)

    def route(s: WF) -> str:
        c = s["data"].get("created") or {}
        return "nutrition" if (c.get("lab_results") or c.get("medications")) else "notify"

    g = StateGraph(WF)
    g.add_node("store", _node("medical_records", store))
    g.add_node("nutrition", _node("nutrition", nutrition))
    g.add_node("validate", _node("preventive_care", validate))
    g.add_node("notify", _node("notification", notify))
    g.set_entry_point("store")
    g.add_conditional_edges("store", route, {"nutrition": "nutrition", "notify": "notify"})
    g.add_edge("nutrition", "validate")
    g.add_edge("validate", "notify")
    g.add_edge("notify", END)
    state = g.compile().invoke(state)
    _finish(state)
    db.commit()
    return {"workflow_run": state["run"], "errors": state["errors"], "created": state["data"].get("created"),
            "recommendation_ids": state["data"].get("recommendation_ids", [])}


# =============================================================================================
# 3) Visit Brief  (records + family tree + medicine guidance + preventive → brief → safety → notify)
# =============================================================================================
def run_prepare_visit(db: Session, member: FamilyMember, visit: DoctorVisit | None, specialty_id: int | None,
                      doctor_name: str | None, trigger: str = "user", commit: bool = True) -> dict:
    state = _start(db, member.family_id, "visit_brief", {"member_id": member.id, "trigger": trigger})
    family = db.get(Family, member.family_id)
    _orchestrator_log(state, ["medical_records.gather", "nutrition.medicine_guidance", "preventive_care.due_items",
                              "visit_summary.build", "preventive_care.validate", "visit_summary.save", "notification.visit_brief"],
                      note=f"trigger={trigger}")

    def gather(s: WF, t: RunTracker):
        rec = MedicalRecordsAgent(db, t)
        snap = rec.member_snapshot(member)
        s["data"]["snap"] = snap
        s["data"]["fh"] = rec.family_history(member.family_id, member.id)
        t.output_summary = f"profile + {len(s['data']['fh'])} family-history items"

    def meds(s: WF, t: RunTracker):
        rec = MedicalRecordsAgent(db, t)
        s["data"]["med_guidance"] = NutritionAgent(db, t).medicine_guidance(s["data"]["snap"], rec.active_medications(member.id))
        t.output_summary = f"{len(s['data']['med_guidance'])} medicine checks"

    def preventive(s: WF, t: RunTracker):
        s["data"]["preventive"] = PreventiveCareAgent(db, t).due_items(s["data"]["snap"], s["data"]["fh"])
        t.output_summary = f"{len(s['data']['preventive'])} preventive items"

    def build(s: WF, t: RunTracker):
        if not get_settings().enable_visit_summary_agent:
            t.skip("Visit Summary Agent disabled")
            return
        vs = VisitSummaryAgent(db, t)
        built = vs.build(member, MedicalRecordsAgent(db, t), visit, specialty_id, doctor_name,
                         s["data"].get("med_guidance", []), s["data"].get("preventive", []))
        s["data"]["built"] = built
        t.output_summary = f"{len(built['points'])} discussion points"

    def validate(s: WF, t: RunTracker):
        built = s["data"].get("built")
        if not built:
            t.skip("nothing to validate")
            return
        pc = PreventiveCareAgent(db, t)
        v = pc.validate([p["text"] for p in built["points"]], "visit_brief.points")
        ov = pc.validate([built["content"].get("overview", "")], "visit_brief.overview")
        if not ov["passed"]:
            built["content"]["overview"] = ""
        v["overview_issues"] = ov["issues"]
        s["data"]["validation"] = v
        brief = VisitSummaryAgent(db, t).save(member, visit, specialty_id, built, v, t.run.id)
        s["data"]["brief_id"] = brief.id
        t.output_summary = f"brief #{brief.id} saved; {len(v['issues'])} items blocked"

    def notify(s: WF, t: RunTracker):
        if not s["data"].get("brief_id"):
            t.skip("no brief")
            return
        when = f" on {visit.visit_date.date().isoformat()}" if visit else ""
        NotificationAgent(db, t).notify(
            family, "visit_brief", f"Discussion points for doctor ready – {member.full_name}",
            f"The points to discuss with the doctor{when}, with the health details to show, are ready.",
            member_id=member.id, link=f"/briefs/{s['data']['brief_id']}",
            dedupe_key=f"brief:{s['data']['brief_id']}", run_id=t.run.id)

    g = StateGraph(WF)
    for name, agent, fn in [("gather", "medical_records", gather), ("meds", "nutrition", meds),
                            ("preventive", "preventive_care", preventive), ("build", "visit_summary", build),
                            ("validate", "preventive_care", validate), ("notify", "notification", notify)]:
        g.add_node(name, _node(agent, fn))
    g.set_entry_point("gather")
    for a, b in [("gather", "meds"), ("meds", "preventive"), ("preventive", "build"), ("build", "validate"),
                 ("validate", "notify"), ("notify", END)]:
        g.add_edge(a, b)
    state = g.compile().invoke(state)
    _finish(state)
    db.commit() if commit else db.flush()
    return {"workflow_run": state["run"], "errors": state["errors"], "brief_id": state["data"].get("brief_id")}


# =============================================================================================
# 4) Weekly family menu
# =============================================================================================
def run_weekly_menu(db: Session, family: Family, trigger: str = "user", commit: bool = True) -> dict:
    state = _start(db, family.id, "weekly_menu", {"trigger": trigger})
    _orchestrator_log(state, ["medical_records.household", "nutrition.medicine_guidance", "nutrition.weekly_menu",
                              "preventive_care.validate", "notification.weekly_menu"], note=f"trigger={trigger}")

    def household(s: WF, t: RunTracker):
        rec = MedicalRecordsAgent(db, t)
        members = list(db.scalars(select(FamilyMember).where(FamilyMember.family_id == family.id,
                                                             FamilyMember.lives_in_household.is_(True))))
        s["data"]["household"] = [rec.member_snapshot(m) for m in members]
        s["data"]["meds"] = {m.id: rec.active_medications(m.id) for m in members}
        t.output_summary = f"{len(members)} household members"

    def plan(s: WF, t: RunTracker):
        if not get_settings().enable_weekly_meal_menu:
            t.skip("weekly menu disabled")
            return
        n = NutritionAgent(db, t)
        hh = s["data"]["household"]
        guidance = {snap["member_id"]: n.medicine_guidance(snap, s["data"]["meds"][snap["member_id"]]) for snap in hh}
        s["data"]["plan"] = n.weekly_menu(hh, guidance, family.cuisine, family.weekly_budget)
        t.output_summary = f"7-day menu, {len(s['data']['plan']['replaced'])} dishes replaced by validator"

    def validate(s: WF, t: RunTracker):
        p = s["data"].get("plan")
        if not p:
            t.skip("no plan")
            return
        texts = [m["dish"] for d in p["days"] for m in d["meals"].values()] + [n for a in p["adjustments"] for n in a["notes"]] \
            + list(p.get("notes", []))
        v = PreventiveCareAgent(db, t).validate(texts, "weekly_menu")
        ws = week_start_for(date.today() + timedelta(days=1 if weekday_name(date.today()) == "sunday" else 0))
        for old in db.scalars(select(MealPlan).where(MealPlan.family_id == family.id, MealPlan.status == "active")):
            old.status = "archived"
        mp = MealPlan(family_id=family.id, week_start=ws, content={k: p[k] for k in p if k != "days"} | {"days": [d["day"] for d in p["days"]]},
                      validation=v, agent_run_id=t.run.id)
        db.add(mp)
        db.flush()
        for i, d in enumerate(p["days"]):
            for meal in ("breakfast", "lunch", "dinner", "snack"):
                m = d["meals"].get(meal)
                if m:
                    groups = []
                    db.add(MealPlanItem(meal_plan_id=mp.id, day_index=i, meal=meal, dish=m["dish"],
                                        ingredients=m.get("ingredients", []), food_groups=groups))
        db.flush()
        s["data"]["meal_plan_id"] = mp.id
        t.output_summary = f"meal plan #{mp.id} saved; safety issues: {len(v['issues'])}"

    def notify(s: WF, t: RunTracker):
        if not s["data"].get("meal_plan_id"):
            t.skip("no plan")
            return
        mp = db.get(MealPlan, s["data"]["meal_plan_id"])
        NotificationAgent(db, t).notify(family, "weekly_menu", "This week's family menu is ready",
                                        "A 7-day menu for the whole family, with notes for each member and a grocery list.",
                                        link=f"/menu", dedupe_key=f"menu:{mp.id}", run_id=t.run.id)
        mp.shared_at = datetime.now(timezone.utc)

    g = StateGraph(WF)
    for name, agent, fn in [("household", "medical_records", household), ("plan", "nutrition", plan),
                            ("validate", "preventive_care", validate), ("notify", "notification", notify)]:
        g.add_node(name, _node(agent, fn))
    g.set_entry_point("household")
    for a, b in [("household", "plan"), ("plan", "validate"), ("validate", "notify"), ("notify", END)]:
        g.add_edge(a, b)
    state = g.compile().invoke(state)
    _finish(state)
    db.commit() if commit else db.flush()
    return {"workflow_run": state["run"], "errors": state["errors"], "meal_plan_id": state["data"].get("meal_plan_id")}


# =============================================================================================
# 5) Daily workflow (scheduler)  — PRD §6.2
# =============================================================================================
def run_daily(db: Session, family: Family, now: datetime | None = None) -> dict:
    s_ = get_settings()
    now = now or datetime.now(timezone.utc)
    today = now.date()
    state = _start(db, family.id, "daily", {"date": today.isoformat()})
    _orchestrator_log(state, ["medical_records.upcoming", "visit_summary (for visits within lead time)",
                              "notification.appointments_followups", "notification.medication_reminders",
                              "weather (if enabled)", "preventive_care.monthly", "nutrition.weekly_menu (menu day)"])

    def upcoming(s: WF, t: RunTracker):
        lead = now + timedelta(hours=s_.visit_brief_lead_hours)
        visits = list(db.scalars(select(DoctorVisit).where(DoctorVisit.family_id == family.id, DoctorVisit.status == "upcoming",
                                                           DoctorVisit.visit_date >= now - timedelta(hours=2),
                                                           DoctorVisit.visit_date <= lead + timedelta(hours=24))))
        t.tool("records.upcoming_visits", {"within_hours": s_.visit_brief_lead_hours + 24}, len(visits))
        due_fu = list(db.scalars(select(DoctorVisit).where(DoctorVisit.family_id == family.id, DoctorVisit.status == "completed",
                                                           DoctorVisit.follow_up_done.is_(False),
                                                           DoctorVisit.follow_up_date.is_not(None),
                                                           DoctorVisit.follow_up_date <= today + timedelta(days=3))))
        t.tool("records.followups_due", {"within_days": 3}, len(due_fu))
        s["data"]["visits"] = [v.id for v in visits]
        s["data"]["followups"] = [v.id for v in due_fu]

    def briefs(s: WF, t: RunTracker):
        made = 0
        for vid in s["data"].get("visits", []):
            v = db.get(DoctorVisit, vid)
            has = db.scalar(select(VisitBrief.id).where(VisitBrief.visit_id == v.id))
            if v.visit_date <= now + timedelta(hours=s_.visit_brief_lead_hours) and not has:
                m = db.get(FamilyMember, v.member_id)
                r = run_prepare_visit(db, m, v, v.specialty_id, v.doctor_name, trigger="scheduler", commit=False)
                t.tool("orchestrator.subworkflow", {"workflow": "visit_brief", "visit_id": v.id}, r["workflow_run"])
                made += 1
        t.output_summary = f"{made} briefs triggered"

    def appointments(s: WF, t: RunTracker):
        na = NotificationAgent(db, t)
        for vid in s["data"].get("visits", []):
            v = db.get(DoctorVisit, vid)
            m = db.get(FamilyMember, v.member_id)
            na.notify(family, "appointment", f"Appointment: {m.full_name}",
                      f"{(v.specialty.name if v.specialty else 'Doctor')} visit"
                      + (f" with {v.doctor_name}" if v.doctor_name else "") + f" on {v.visit_date.strftime('%a %d %b %Y')}.",
                      member_id=m.id, link="/visits", dedupe_key=f"appt:{v.id}:{today}", run_id=t.run.id)
        for vid in s["data"].get("followups", []):
            v = db.get(DoctorVisit, vid)
            m = db.get(FamilyMember, v.member_id)
            na.notify(family, "appointment", f"Follow-up due: {m.full_name}",
                      f"A follow-up from the visit with {v.doctor_name or 'the doctor'} is due on {v.follow_up_date.isoformat()}. "
                      "Book it if you have not already.",
                      member_id=m.id, link="/visits", dedupe_key=f"fu:{v.id}:{today}", run_id=t.run.id)

    def medication(s: WF, t: RunTracker):
        na = NotificationAgent(db, t)
        members = {m.id: m for m in db.scalars(select(FamilyMember).where(FamilyMember.family_id == family.id))}
        for m in members.values():
            meds = [x for x in db.scalars(select(Medication).where(Medication.member_id == m.id, Medication.active.is_(True)))
                    if x.reminder_times and (not x.end_date or x.end_date >= today)]
            if meds:
                lines = "; ".join(f"{x.name_as_written} at {', '.join(x.reminder_times)}" for x in meds)
                na.notify(family, "medication", f"Today's medicine times for {m.full_name}",
                          f"As you entered them: {lines}.", member_id=m.id, link=f"/members/{m.id}",
                          dedupe_key=f"med:{m.id}:{today}", run_id=t.run.id)
        for r in db.scalars(select(Reminder).where(Reminder.family_id == family.id, Reminder.active.is_(True))):
            na.notify(family, "wellness" if r.kind != "medication" else "medication", r.title,
                      f"Your reminder for {r.time_of_day}.", member_id=r.member_id,
                      dedupe_key=f"rem:{r.id}:{today}", run_id=t.run.id)

    def weather(s: WF, t: RunTracker):
        wa = WeatherAgent(db, t)
        w = wa.fetch(family)
        if not w:
            t.skip("no weather data")
            return
        na = NotificationAgent(db, t)
        for p in wa.precautions(w, family):
            na.notify(family, "weather", p["title"], p["body"], dedupe_key=f"wx:{p['key']}:{today}", run_id=t.run.id)
        t.output_summary = f"max {w['temp_max']}°C"

    def preventive(s: WF, t: RunTracker):
        rec = MedicalRecordsAgent(db, t)
        pc = PreventiveCareAgent(db, t)
        na = NotificationAgent(db, t)
        month = today.strftime("%Y-%m")
        for m in db.scalars(select(FamilyMember).where(FamilyMember.family_id == family.id)):
            snap = rec.member_snapshot(m)
            for item in pc.due_items(snap, rec.family_history(family.id, m.id))[:2]:
                na.notify(family, "preventive", f"For {m.full_name}: general health check", item["text"] + f" (Source: {item['source']})",
                          member_id=m.id, dedupe_key=f"prev:{m.id}:{item['key']}:{month}", run_id=t.run.id)

    def menu(s: WF, t: RunTracker):
        has = db.scalar(select(MealPlan.id).where(MealPlan.family_id == family.id, MealPlan.created_at >= now - timedelta(days=6)))
        if has:
            t.skip("menu already made this week")
            return
        r = run_weekly_menu(db, family, trigger="scheduler", commit=False)
        t.tool("orchestrator.subworkflow", {"workflow": "weekly_menu"}, r["workflow_run"])

    def route_weather(s: WF) -> str:
        return "weather" if s_.enable_weather_agent else "preventive"

    def route_menu(s: WF) -> str:
        return "menu" if (s_.enable_weekly_meal_menu and weekday_name(today) == (family.menu_day or s_.weekly_menu_day)) else "end"

    g = StateGraph(WF)
    for name, agent, fn in [("upcoming", "medical_records", upcoming), ("briefs", "visit_summary", briefs),
                            ("appointments", "notification", appointments), ("medication", "notification", medication),
                            ("weather", "weather", weather), ("preventive", "preventive_care", preventive),
                            ("menu", "nutrition", menu)]:
        g.add_node(name, _node(agent, fn))
    g.set_entry_point("upcoming")
    g.add_edge("upcoming", "briefs")
    g.add_edge("briefs", "appointments")
    g.add_edge("appointments", "medication")
    g.add_conditional_edges("medication", route_weather, {"weather": "weather", "preventive": "preventive"})
    g.add_edge("weather", "preventive")
    g.add_conditional_edges("preventive", route_menu, {"menu": "menu", "end": END})
    g.add_edge("menu", END)
    state = g.compile().invoke(state)
    _finish(state)
    db.commit()
    return {"workflow_run": state["run"], "errors": state["errors"]}
