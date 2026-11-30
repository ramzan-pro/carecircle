"""Doctor visits, Visit Briefs, discussion points and post-visit capture (PRD §3)."""
from datetime import date, datetime

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import jobs
from ..db import get_db
from ..models import Doctor, DoctorVisit, FamilyMember, Specialty, User, VisitBrief, VisitDiscussionPoint
from ..pdf import brief_pdf
from ..ratelimit import ai_limit
from ..security import audit, current_user, get_member, owned
from ..workflows import run_prepare_visit
from .common import to_dict

router = APIRouter(prefix="/api", tags=["visits"])


def _visit_out(db: Session, v: DoctorVisit) -> dict:
    d = to_dict(v)
    d["specialty"] = v.specialty.name if v.specialty else None
    m = db.get(FamilyMember, v.member_id)
    d["member_name"] = m.full_name if m else None
    b = db.scalar(select(VisitBrief).where(VisitBrief.visit_id == v.id).order_by(VisitBrief.version.desc()))
    d["brief_id"] = b.id if b else None
    return d


class VisitIn(BaseModel):
    member_id: int
    visit_date: datetime
    doctor_name: str | None = None
    specialty_id: int | None = None
    hospital: str | None = None
    reason: str | None = None
    symptoms_since: str | None = None
    notes: str | None = None
    status: str | None = None


@router.get("/specialties")
def specialties(db: Session = Depends(get_db)):
    return [to_dict(s) for s in db.scalars(select(Specialty).where(Specialty.active.is_(True)).order_by(Specialty.id))]


@router.get("/visits")
def list_visits(member_id: int | None = None, user: User = Depends(current_user), db: Session = Depends(get_db)):
    q = select(DoctorVisit).where(DoctorVisit.family_id == user.family_id)
    if member_id:
        q = q.where(DoctorVisit.member_id == member_id)
    return [_visit_out(db, v) for v in db.scalars(q.order_by(DoctorVisit.visit_date.desc()))]


@router.post("/visits")
def create_visit(body: VisitIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    m = get_member(db, user, body.member_id)
    data = body.model_dump()
    status = data.pop("status") or ("upcoming" if body.visit_date.date() >= date.today() else "completed")
    v = DoctorVisit(family_id=user.family_id, status=status, **data)
    db.add(v)
    if body.doctor_name and not db.scalar(select(Doctor).where(Doctor.family_id == user.family_id, Doctor.name == body.doctor_name)):
        db.add(Doctor(family_id=user.family_id, name=body.doctor_name, specialty_id=body.specialty_id, clinic=body.hospital))
    db.flush()
    audit(db, user, "create", "visit", v.id, {"member_id": m.id})
    db.commit()
    return _visit_out(db, v)


@router.get("/visits/{vid}")
def get_visit(vid: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    v = owned(db.get(DoctorVisit, vid), user, "Visit")
    out = _visit_out(db, v)
    out["points"] = [to_dict(p) for p in db.scalars(select(VisitDiscussionPoint).where(
        VisitDiscussionPoint.brief_id == out["brief_id"], VisitDiscussionPoint.removed.is_(False))
        .order_by(VisitDiscussionPoint.sort_order))] if out["brief_id"] else []
    return out


@router.patch("/visits/{vid}")
def update_visit(vid: int, body: dict, user: User = Depends(current_user), db: Session = Depends(get_db)):
    v = owned(db.get(DoctorVisit, vid), user, "Visit")
    for k in ("doctor_name", "specialty_id", "hospital", "reason", "symptoms_since", "diagnosis", "instructions", "notes",
              "status", "follow_up_done"):
        if k in body:
            setattr(v, k, body[k])
    if "visit_date" in body and body["visit_date"]:
        v.visit_date = datetime.fromisoformat(body["visit_date"])
    if "follow_up_date" in body:
        v.follow_up_date = date.fromisoformat(body["follow_up_date"][:10]) if body["follow_up_date"] else None
    audit(db, user, "update", "visit", v.id, {"fields": sorted(body)})
    db.commit()
    return _visit_out(db, v)


class CompleteIn(BaseModel):
    diagnosis: str | None = None
    instructions: str | None = None
    follow_up_date: date | None = None
    notes: str | None = None
    points: list[dict] = []  # [{id, discussed: bool, doctor_answer}]


@router.post("/visits/{vid}/complete")
def complete_visit(vid: int, body: CompleteIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Post-visit capture (PRD §3.5). Points marked not discussed carry into the next brief."""
    v = owned(db.get(DoctorVisit, vid), user, "Visit")
    v.status = "completed"
    for k in ("diagnosis", "instructions", "follow_up_date", "notes"):
        val = getattr(body, k)
        if val is not None:
            setattr(v, k, val)
    for p in body.points:
        pt = owned(db.get(VisitDiscussionPoint, int(p["id"])), user, "Point")
        pt.discussed = p.get("discussed")
        pt.doctor_answer = p.get("doctor_answer")
        pt.visit_id = v.id
    # previous follow-ups for this member/specialty are considered done once the member has been seen again
    for old in db.scalars(select(DoctorVisit).where(DoctorVisit.member_id == v.member_id, DoctorVisit.id != v.id,
                                                    DoctorVisit.specialty_id == v.specialty_id,
                                                    DoctorVisit.follow_up_done.is_(False),
                                                    DoctorVisit.follow_up_date.is_not(None))):
        old.follow_up_done = True
    audit(db, user, "complete", "visit", v.id)
    db.commit()
    return _visit_out(db, v)


@router.delete("/visits/{vid}")
def delete_visit(vid: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    v = owned(db.get(DoctorVisit, vid), user, "Visit")
    db.delete(v)
    audit(db, user, "delete", "visit", vid)
    db.commit()
    return {"ok": True}


# ------------------------------------------------------------------ Visit Brief
class PrepareIn(BaseModel):
    member_id: int
    visit_id: int | None = None
    specialty_id: int | None = None
    doctor_name: str | None = None


@router.post("/briefs/prepare")
def prepare_brief(body: PrepareIn, background: BackgroundTasks, user: User = Depends(ai_limit),
                  db: Session = Depends(get_db)):
    """Starts preparing discussion points in the background; poll GET /api/jobs/{job_id}."""
    m = get_member(db, user, body.member_id)
    v = owned(db.get(DoctorVisit, body.visit_id), user, "Visit") if body.visit_id else None
    if v and v.member_id != m.id:
        raise HTTPException(400, "Visit belongs to another member")
    member_id, visit_id = m.id, (v.id if v else None)
    specialty_id = body.specialty_id or (v.specialty_id if v else None)
    doctor = body.doctor_name or (v.doctor_name if v else None)

    def work(s: Session) -> dict:
        return run_prepare_visit(s, s.get(FamilyMember, member_id), s.get(DoctorVisit, visit_id) if visit_id else None,
                                 specialty_id, doctor, trigger="user")
    return jobs.start(background, user.family_id, "discussion_points", work,
                      ok=lambda r: None if r.get("brief_id") else "Discussion points could not be prepared. Please try again.")


@router.get("/briefs")
def list_briefs(member_id: int | None = None, user: User = Depends(current_user), db: Session = Depends(get_db)):
    q = select(VisitBrief).where(VisitBrief.family_id == user.family_id)
    if member_id:
        q = q.where(VisitBrief.member_id == member_id)
    out = []
    for b in db.scalars(q.order_by(VisitBrief.created_at.desc()).limit(50)):
        out.append({"id": b.id, "member_id": b.member_id, "member": b.content["member"]["name"], "visit_id": b.visit_id,
                    "specialty": b.content["visit"].get("specialty"), "visit_date": b.content["visit"].get("date"),
                    "version": b.version, "created_at": b.created_at.isoformat()})
    return out


@router.get("/briefs/{bid}")
def get_brief(bid: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    b = owned(db.get(VisitBrief, bid), user, "Brief")
    pts = db.scalars(select(VisitDiscussionPoint).where(VisitDiscussionPoint.brief_id == b.id,
                                                        VisitDiscussionPoint.removed.is_(False))
                     .order_by(VisitDiscussionPoint.sort_order))
    audit(db, user, "view", "visit_brief", b.id)
    db.commit()
    return {**to_dict(b), "points": [to_dict(p) for p in pts]}


class PointIn(BaseModel):
    text: str


@router.post("/briefs/{bid}/points")
def add_point(bid: int, body: PointIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    b = owned(db.get(VisitBrief, bid), user, "Brief")
    n = len(list(db.scalars(select(VisitDiscussionPoint.id).where(VisitDiscussionPoint.brief_id == b.id))))
    p = VisitDiscussionPoint(family_id=b.family_id, brief_id=b.id, member_id=b.member_id, visit_id=b.visit_id, text=body.text,
                             origin_rule="user_added", priority=1, user_added=True, sort_order=n)
    db.add(p)
    db.commit()
    return to_dict(p)


@router.patch("/points/{pid}")
def update_point(pid: int, body: dict, user: User = Depends(current_user), db: Session = Depends(get_db)):
    p = owned(db.get(VisitDiscussionPoint, pid), user, "Point")
    for k in ("text", "removed", "discussed", "doctor_answer", "sort_order", "priority"):
        if k in body:
            setattr(p, k, body[k])
    db.commit()
    return to_dict(p)


@router.post("/briefs/{bid}/reorder")
def reorder(bid: int, body: dict, user: User = Depends(current_user), db: Session = Depends(get_db)):
    b = owned(db.get(VisitBrief, bid), user, "Brief")
    for i, pid in enumerate(body.get("ids", [])):
        p = db.get(VisitDiscussionPoint, int(pid))
        if p and p.brief_id == b.id:
            p.sort_order = i
    db.commit()
    return {"ok": True}


@router.get("/briefs/{bid}/pdf")
def brief_as_pdf(bid: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    b = owned(db.get(VisitBrief, bid), user, "Brief")
    pts = [to_dict(p) for p in db.scalars(select(VisitDiscussionPoint).where(
        VisitDiscussionPoint.brief_id == b.id, VisitDiscussionPoint.removed.is_(False)).order_by(VisitDiscussionPoint.sort_order))]
    data = brief_pdf(b.content, pts, b.content["member"]["name"], b.created_at.date().isoformat())
    audit(db, user, "export", "visit_brief", b.id, {"format": "pdf"})
    db.commit()
    return Response(data, media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="visit-brief-{b.id}.pdf"'})
