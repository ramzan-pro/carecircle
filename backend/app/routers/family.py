"""Family, members, relatives, family tree, conditions, allergies, diet, medications, reminders."""
from datetime import date

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from ..agents.base import RunTracker, new_workflow_run
from ..agents.nutrition import NutritionAgent
from ..agents.records import MedicalRecordsAgent
from ..db import get_db
from ..models import (Allergy, DietaryPreference, DoctorVisit, Family, FamilyMember, LabResult, MedicalCondition,
                      MedicalDocument, Medication, NutritionRecommendation, Relationship, Relative, Reminder, User)
from ..services.family_tree import family_history, mkey, tree_view
from ..security import audit, current_user, get_member, owned
from .common import apply, to_dict

router = APIRouter(prefix="/api", tags=["family"])

FAMILY_FIELDS = {"name", "cuisine", "weekly_budget", "menu_day", "location_name", "latitude", "longitude", "notification_email"}
MEMBER_FIELDS = {"full_name", "date_of_birth", "gender", "relationship_label", "blood_group", "height_cm", "weight_kg",
                 "measured_on", "emergency_contact", "lives_in_household", "guardian_consent"}


def _dates(d: dict, *keys):
    for k in keys:
        if d.get(k):
            d[k] = date.fromisoformat(str(d[k])[:10])
        elif k in d:
            d[k] = None
    return d


# ------------------------------------------------------------------ family
@router.get("/family")
def get_family(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return to_dict(db.get(Family, user.family_id))


@router.patch("/family")
def update_family(body: dict, user: User = Depends(current_user), db: Session = Depends(get_db)):
    fam = db.get(Family, user.family_id)
    apply(fam, body, FAMILY_FIELDS)
    audit(db, user, "update", "family", fam.id, {"fields": sorted(set(body) & FAMILY_FIELDS)})
    db.commit()
    return to_dict(fam)


# ------------------------------------------------------------------ members
class MemberIn(BaseModel):
    full_name: str
    relationship_label: str
    date_of_birth: date | None = None
    gender: str | None = None
    blood_group: str | None = None
    height_cm: float | None = None
    weight_kg: float | None = None
    measured_on: date | None = None
    emergency_contact: str | None = None
    lives_in_household: bool = True
    guardian_consent: bool = False
    diet_type: str = "non_vegetarian"


def _member_out(db: Session, m: FamilyMember) -> dict:
    d = to_dict(m)
    snap = MedicalRecordsAgent(db, RunTracker(db, None, "", "", "")).member_snapshot(m)
    d.update(age=snap["age"], age_group=snap["age_group"], allergies=snap["allergies"], conditions=snap["conditions"],
             diet_type=snap["diet_type"], restrictions=snap["restrictions"], organic_preference=snap["organic_preference"],
             person_key=mkey(m.id))
    return d


@router.get("/members")
def list_members(user: User = Depends(current_user), db: Session = Depends(get_db)):
    ms = db.scalars(select(FamilyMember).where(FamilyMember.family_id == user.family_id).order_by(FamilyMember.date_of_birth))
    return [_member_out(db, m) for m in ms]


@router.post("/members")
def create_member(body: MemberIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    data = body.model_dump()
    diet = data.pop("diet_type")
    m = FamilyMember(family_id=user.family_id, **data)
    if m.date_of_birth and (date.today() - m.date_of_birth).days < 18 * 365 and not m.guardian_consent:
        raise HTTPException(400, "Guardian consent is required to keep a child's health records")
    db.add(m)
    db.flush()
    db.add(DietaryPreference(family_id=user.family_id, member_id=m.id, diet_type=diet))
    audit(db, user, "create", "member", m.id)
    db.commit()
    return _member_out(db, m)


@router.get("/members/{member_id}")
def get_member_detail(member_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    m = get_member(db, user, member_id)
    out = _member_out(db, m)
    out["medications"] = [to_dict(x) for x in db.scalars(select(Medication).where(Medication.member_id == m.id)
                                                         .order_by(Medication.active.desc(), Medication.start_date.desc()))]
    out["lab_results"] = [to_dict(x) for x in db.scalars(select(LabResult).where(LabResult.member_id == m.id)
                                                         .order_by(LabResult.taken_on.desc().nullslast()))]
    out["family_history"] = family_history(db, user.family_id, m.id)
    out["recommendations"] = [to_dict(x) for x in db.scalars(select(NutritionRecommendation).where(
        NutritionRecommendation.member_id == m.id, NutritionRecommendation.status != "dismissed")
        .order_by(NutritionRecommendation.created_at.desc()))]
    audit(db, user, "view", "member_record", m.id)
    db.commit()
    return out


@router.patch("/members/{member_id}")
def update_member(member_id: int, body: dict, user: User = Depends(current_user), db: Session = Depends(get_db)):
    m = get_member(db, user, member_id)
    body = _dates(dict(body), "date_of_birth", "measured_on")
    apply(m, body, MEMBER_FIELDS)
    pref = db.scalar(select(DietaryPreference).where(DietaryPreference.member_id == m.id))
    if pref is None:
        pref = DietaryPreference(family_id=user.family_id, member_id=m.id)
        db.add(pref)
    apply(pref, body, {"diet_type", "restrictions", "organic_preference"})
    audit(db, user, "update", "member", m.id, {"fields": sorted(body)})
    db.commit()
    return _member_out(db, m)


@router.delete("/members/{member_id}")
def delete_member(member_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    m = get_member(db, user, member_id)
    k = mkey(m.id)
    for e in db.scalars(select(Relationship).where(Relationship.family_id == user.family_id,
                                                   or_(Relationship.from_key == k, Relationship.to_key == k))):
        db.delete(e)
    for c in db.scalars(select(MedicalCondition).where(MedicalCondition.person_key == k)):
        db.delete(c)
    db.delete(m)
    audit(db, user, "delete", "member", member_id)
    db.commit()
    return {"ok": True}


@router.get("/members/{member_id}/timeline")
def timeline(member_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    m = get_member(db, user, member_id)
    ev = []
    for v in db.scalars(select(DoctorVisit).where(DoctorVisit.member_id == m.id)):
        ev.append({"type": "visit", "date": v.visit_date.date().isoformat(), "id": v.id, "status": v.status,
                   "title": f"{v.specialty.name if v.specialty else 'Doctor'} visit" + (f" – {v.doctor_name}" if v.doctor_name else ""),
                   "detail": v.diagnosis or v.reason})
    for d in db.scalars(select(MedicalDocument).where(MedicalDocument.member_id == m.id)):
        ev.append({"type": "document", "date": d.uploaded_at.date().isoformat(), "id": d.id, "status": d.status,
                   "title": f"{d.doc_type.replace('_', ' ').title()} uploaded", "detail": d.filename})
    for r in db.scalars(select(LabResult).where(LabResult.member_id == m.id, LabResult.verified.is_(True))):
        ev.append({"type": "result", "date": (r.taken_on or r.created_at.date()).isoformat(), "id": r.id, "status": r.flag,
                   "title": f"{r.test_name}: {r.value_text} {r.unit or ''}", "detail": f"Printed range {r.ref_text or '—'}"})
    for x in db.scalars(select(Medication).where(Medication.member_id == m.id)):
        ev.append({"type": "medication", "date": (x.start_date or x.created_at.date()).isoformat(), "id": x.id,
                   "status": "active" if x.active else "stopped", "title": f"Started {x.name_as_written} {x.strength or ''}",
                   "detail": x.dosage_instructions})
    ev.sort(key=lambda e: e["date"], reverse=True)
    return ev


# ------------------------------------------------------------------ relatives & tree
class RelativeIn(BaseModel):
    full_name: str
    gender: str | None = None
    is_living: bool = True
    birth_year: int | None = None
    notes: str | None = None


@router.get("/tree")
def get_tree(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return tree_view(db, user.family_id)


@router.post("/relatives")
def add_relative(body: RelativeIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    r = Relative(family_id=user.family_id, **body.model_dump())
    db.add(r)
    db.flush()
    audit(db, user, "create", "relative", r.id)
    db.commit()
    return to_dict(r) | {"person_key": f"r:{r.id}"}


@router.delete("/relatives/{rid}")
def delete_relative(rid: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    r = owned(db.get(Relative, rid), user, "Relative")
    k = f"r:{r.id}"
    for e in db.scalars(select(Relationship).where(Relationship.family_id == user.family_id,
                                                   or_(Relationship.from_key == k, Relationship.to_key == k))):
        db.delete(e)
    for c in db.scalars(select(MedicalCondition).where(MedicalCondition.person_key == k)):
        db.delete(c)
    db.delete(r)
    db.commit()
    return {"ok": True}


def _check_key(db: Session, user: User, key: str):
    kind, _, sid = key.partition(":")
    obj = db.get(FamilyMember if kind == "m" else Relative, int(sid)) if kind in ("m", "r") and sid.isdigit() else None
    owned(obj, user, "Person")


class EdgeIn(BaseModel):
    kind: str  # parent | spouse
    from_key: str
    to_key: str


@router.post("/relationships")
def add_edge(body: EdgeIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    if body.kind not in ("parent", "spouse") or body.from_key == body.to_key:
        raise HTTPException(400, "Invalid relationship")
    _check_key(db, user, body.from_key)
    _check_key(db, user, body.to_key)
    e = Relationship(family_id=user.family_id, **body.model_dump())
    db.add(e)
    db.commit()
    return {"id": e.id}


@router.delete("/relationships/{eid}")
def delete_edge(eid: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    db.delete(owned(db.get(Relationship, eid), user, "Relationship"))
    db.commit()
    return {"ok": True}


# ------------------------------------------------------------------ conditions (members + relatives)
class ConditionIn(BaseModel):
    person_key: str
    name: str
    onset_age: int | None = None
    source: str = "user_reported"
    notes: str | None = None


@router.post("/conditions")
def add_condition(body: ConditionIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    _check_key(db, user, body.person_key)
    if body.source not in ("user_reported", "doctor_documented", "user_confirmed"):
        raise HTTPException(400, "Invalid source")
    c = MedicalCondition(family_id=user.family_id, verified=body.source != "user_reported", **body.model_dump())
    db.add(c)
    db.flush()
    audit(db, user, "create", "condition", c.id)
    db.commit()
    return to_dict(c)


@router.delete("/conditions/{cid}")
def delete_condition(cid: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    db.delete(owned(db.get(MedicalCondition, cid), user, "Condition"))
    audit(db, user, "delete", "condition", cid)
    db.commit()
    return {"ok": True}


# ------------------------------------------------------------------ allergies
class AllergyIn(BaseModel):
    allergen: str
    category: str = "food"
    reaction: str | None = None
    severity: str = "moderate"


@router.post("/members/{member_id}/allergies")
def add_allergy(member_id: int, body: AllergyIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    m = get_member(db, user, member_id)
    a = Allergy(family_id=user.family_id, member_id=m.id, **body.model_dump())
    db.add(a)
    audit(db, user, "create", "allergy", m.id)
    db.commit()
    return to_dict(a)


@router.delete("/allergies/{aid}")
def delete_allergy(aid: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    db.delete(owned(db.get(Allergy, aid), user, "Allergy"))
    db.commit()
    return {"ok": True}


@router.get("/members/{member_id}/allergies")
def list_allergies(member_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    m = get_member(db, user, member_id)
    return [to_dict(a) for a in db.scalars(select(Allergy).where(Allergy.member_id == m.id))]


# ------------------------------------------------------------------ medications (manual entry / edits)
class MedicationIn(BaseModel):
    name_as_written: str
    generic_name: str | None = None
    strength: str | None = None
    dosage_instructions: str | None = None
    start_date: date | None = None
    end_date: date | None = None
    prescribed_by: str | None = None
    reminder_times: list[str] = []


@router.post("/members/{member_id}/medications")
def add_medication(member_id: int, body: MedicationIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    m = get_member(db, user, member_id)
    x = Medication(family_id=user.family_id, member_id=m.id, source="user_reported", verified=True, **body.model_dump())
    if not x.generic_name:
        from ..agents.document import DocumentIntelligenceAgent
        x.generic_name = DocumentIntelligenceAgent(db, RunTracker(db, None, "", "", "")).map_generic(x.name_as_written)[0]
    db.add(x)
    audit(db, user, "create", "medication", m.id)
    db.commit()
    return to_dict(x)


@router.patch("/medications/{mid}")
def update_medication(mid: int, body: dict, user: User = Depends(current_user), db: Session = Depends(get_db)):
    x = owned(db.get(Medication, mid), user, "Medication")
    body = _dates(dict(body), "start_date", "end_date") if ("start_date" in body or "end_date" in body) else body
    apply(x, body, {"generic_name", "reminder_times", "user_notes", "active", "end_date", "start_date", "strength"})
    audit(db, user, "update", "medication", x.id, {"fields": sorted(body)})
    db.commit()
    return to_dict(x)


@router.get("/members/{member_id}/medicine-guidance")
def medicine_guidance(member_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Live medicine-based nutrient guidance for all active medicines (PRD §5.3)."""
    m = get_member(db, user, member_id)
    run = new_workflow_run()
    with RunTracker(db, user.family_id, "medicine_guidance", run, "nutrition", input_summary=f"member {m.id}") as t:
        rec = MedicalRecordsAgent(db, t)
        snap = rec.member_snapshot(m)
        out = NutritionAgent(db, t).medicine_guidance(snap, rec.active_medications(m.id))
        t.output_summary = f"{len(out)} items"
    db.commit()
    return out


# ------------------------------------------------------------------ reminders
class ReminderIn(BaseModel):
    member_id: int | None = None
    kind: str = "wellness"
    title: str
    time_of_day: str = "08:00"


@router.get("/reminders")
def list_reminders(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return [to_dict(r) for r in db.scalars(select(Reminder).where(Reminder.family_id == user.family_id))]


@router.post("/reminders")
def add_reminder(body: ReminderIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    if body.member_id:
        get_member(db, user, body.member_id)
    r = Reminder(family_id=user.family_id, **body.model_dump())
    db.add(r)
    db.commit()
    return to_dict(r)


@router.delete("/reminders/{rid}")
def delete_reminder(rid: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    db.delete(owned(db.get(Reminder, rid), user, "Reminder"))
    db.commit()
    return {"ok": True}
