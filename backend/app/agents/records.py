"""Medical Records Agent: the only agent that reads/writes clinical records (PRD §7)."""
from __future__ import annotations

import re
from datetime import date, datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import (Allergy, DietaryPreference, DoctorVisit, FamilyMember, LabResult, MedicalCondition,
                      MedicalDocument, Medication, NutritionRecommendation, Specialty, VisitDiscussionPoint)
from ..services.family_tree import family_history, mkey
from .base import RunTracker


def age_years(dob: date | None, on: date | None = None) -> int | None:
    if not dob:
        return None
    on = on or date.today()
    return on.year - dob.year - ((on.month, on.day) < (dob.month, dob.day))


def age_months(dob: date | None) -> int | None:
    if not dob:
        return None
    t = date.today()
    return (t.year - dob.year) * 12 + t.month - dob.month - (1 if t.day < dob.day else 0)


def age_group(dob: date | None) -> str:
    m = age_months(dob)
    if m is None:
        return "adult"
    if m < 12:
        return "infant"
    if m < 60:
        return "toddler"
    if m < 13 * 12:
        return "child"
    if m < 18 * 12:
        return "teen"
    if m < 60 * 12:
        return "adult"
    return "older_adult"


def _matches(text: str, keywords: list[str]) -> bool:
    t = text.lower()
    return any(k in t for k in keywords)


class MedicalRecordsAgent:
    name = "medical_records"

    def __init__(self, db: Session, t: RunTracker):
        self.db, self.t = db, t

    # ------------------------------------------------------------------ read tools
    def member_snapshot(self, member: FamilyMember) -> dict:
        db = self.db
        allergies = list(db.scalars(select(Allergy).where(Allergy.member_id == member.id)))
        conds = list(db.scalars(select(MedicalCondition).where(MedicalCondition.person_key == mkey(member.id),
                                                                MedicalCondition.status == "active")))
        pref = db.scalar(select(DietaryPreference).where(DietaryPreference.member_id == member.id))
        snap = {
            "member_id": member.id, "name": member.full_name, "age": age_years(member.date_of_birth),
            "age_months": age_months(member.date_of_birth), "age_group": age_group(member.date_of_birth),
            "gender": member.gender, "relationship": member.relationship_label, "blood_group": member.blood_group,
            "height_cm": member.height_cm, "weight_kg": member.weight_kg,
            "measured_on": member.measured_on.isoformat() if member.measured_on else None,
            "allergies": [{"allergen": a.allergen, "category": a.category, "severity": a.severity, "reaction": a.reaction} for a in allergies],
            "conditions": [{"id": c.id, "name": c.name, "source": c.source, "verified": c.verified} for c in conds],
            "diet_type": pref.diet_type if pref else "non_vegetarian",
            "restrictions": pref.restrictions if pref else [],
            "organic_preference": pref.organic_preference if pref else False,
            "is_synthetic": member.is_synthetic,
        }
        self.t.tool("records.member_snapshot", {"member_id": member.id},
                    f"{len(allergies)} allergies, {len(conds)} conditions")
        return snap

    def active_medications(self, member_id: int) -> list[Medication]:
        meds = list(self.db.scalars(select(Medication).where(Medication.member_id == member_id, Medication.active.is_(True))
                                    .order_by(Medication.start_date)))
        today = date.today()
        meds = [m for m in meds if not m.end_date or m.end_date >= today]
        self.t.tool("records.active_medications", {"member_id": member_id}, [m.generic_name or m.name_as_written for m in meds])
        return meds

    def lab_results(self, member_id: int, keywords: list[str] | None = None, limit: int = 12) -> list[dict]:
        rows = list(self.db.scalars(select(LabResult).where(LabResult.member_id == member_id, LabResult.verified.is_(True))
                                    .order_by(LabResult.taken_on.desc().nullslast(), LabResult.id.desc())))
        latest: dict[str, dict] = {}
        for r in rows:
            k = r.test_name.lower().strip()
            if keywords and not _matches(k, keywords):
                continue
            if k not in latest:
                latest[k] = {"id": r.id, "test_name": r.test_name, "value": r.value_text, "value_num": r.value_num,
                             "unit": r.unit, "ref": r.ref_text, "flag": r.flag,
                             "date": r.taken_on.isoformat() if r.taken_on else None, "document_id": r.document_id,
                             "source": r.source, "previous": None, "trend": None}
            elif latest[k]["previous"] is None:
                latest[k]["previous"] = {"value": r.value_text, "date": r.taken_on.isoformat() if r.taken_on else None}
                cur, prev = latest[k]["value_num"], r.value_num
                if cur is not None and prev is not None:
                    latest[k]["trend"] = "up" if cur > prev else "down" if cur < prev else "same"
        out = list(latest.values())[:limit]
        self.t.tool("records.lab_results", {"member_id": member_id, "keywords": keywords}, f"{len(out)} tests")
        return out

    def visits(self, member_id: int, specialty_id: int | None = None, limit: int = 3) -> list[dict]:
        q = select(DoctorVisit).where(DoctorVisit.member_id == member_id, DoctorVisit.status == "completed")
        if specialty_id:
            q = q.where(DoctorVisit.specialty_id == specialty_id)
        rows = list(self.db.scalars(q.order_by(DoctorVisit.visit_date.desc()).limit(limit)))
        self.t.tool("records.visits", {"member_id": member_id, "specialty_id": specialty_id}, f"{len(rows)} visits")
        return [{"id": v.id, "date": v.visit_date.date().isoformat(), "doctor": v.doctor_name,
                 "specialty": v.specialty.name if v.specialty else None, "diagnosis": v.diagnosis,
                 "instructions": v.instructions,
                 "follow_up_date": v.follow_up_date.isoformat() if v.follow_up_date else None,
                 "follow_up_done": v.follow_up_done} for v in rows]

    def open_followups(self, member_id: int) -> list[dict]:
        rows = list(self.db.scalars(select(DoctorVisit).where(
            DoctorVisit.member_id == member_id, DoctorVisit.status == "completed",
            DoctorVisit.follow_up_date.is_not(None), DoctorVisit.follow_up_done.is_(False))))
        self.t.tool("records.open_followups", {"member_id": member_id}, len(rows))
        return [{"visit_id": v.id, "follow_up_date": v.follow_up_date.isoformat(), "doctor": v.doctor_name,
                 "specialty": v.specialty.name if v.specialty else None, "instructions": v.instructions} for v in rows]

    def carried_points(self, member_id: int) -> list[VisitDiscussionPoint]:
        rows = list(self.db.scalars(select(VisitDiscussionPoint).where(
            VisitDiscussionPoint.member_id == member_id, VisitDiscussionPoint.removed.is_(False))
            .order_by(VisitDiscussionPoint.id.desc())))
        # the latest copy of each point decides: carry it only if it was marked "not discussed"
        seen, out = set(), []
        for p in rows:
            if p.discussed is None and p.visit_id is not None:
                # still open on a brief that has not been reviewed yet; an older "not discussed" copy stays relevant
                continue
            if p.text in seen:
                continue
            seen.add(p.text)
            if p.discussed is False:
                out.append(p)
        self.t.tool("records.not_discussed_points", {"member_id": member_id}, len(out))
        return out

    def family_history(self, family_id: int, member_id: int) -> list[dict]:
        fh = family_history(self.db, family_id, member_id)
        self.t.tool("records.family_history", {"member_id": member_id},
                    [f"{x['relationship']}: {x['condition']}" for x in fh])
        return fh

    def changes_since(self, member_id: int, since: datetime | None) -> dict:
        if since is None:
            return {"since": None, "new_results": 0, "new_medicines": [], "stopped_medicines": [], "new_documents": 0}
        db = self.db
        new_labs = list(db.scalars(select(LabResult).where(LabResult.member_id == member_id, LabResult.created_at > since)))
        new_meds = list(db.scalars(select(Medication).where(Medication.member_id == member_id, Medication.created_at > since)))
        stopped = list(db.scalars(select(Medication).where(Medication.member_id == member_id,
                                                           Medication.end_date.is_not(None),
                                                           Medication.end_date >= since.date(),
                                                           Medication.end_date <= date.today())))
        docs = list(db.scalars(select(MedicalDocument).where(MedicalDocument.member_id == member_id,
                                                             MedicalDocument.uploaded_at > since)))
        out = {"since": since.date().isoformat(), "new_results": len(new_labs),
               "new_medicines": [m.name_as_written for m in new_meds],
               "stopped_medicines": [m.name_as_written for m in stopped], "new_documents": len(docs)}
        self.t.tool("records.changes_since", {"member_id": member_id, "since": out["since"]}, out)
        return out

    def specialty(self, specialty_id: int | None) -> Specialty | None:
        return self.db.get(Specialty, specialty_id) if specialty_id else None

    # ------------------------------------------------------------------ write tools
    def store_verified(self, doc: MedicalDocument, member: FamilyMember, data: dict) -> dict:
        """Persist user-verified extraction. Returns ids of created records."""
        db = self.db
        doc_date = _to_date(data.get("document_date"))
        created = {"lab_results": [], "medications": [], "conditions": [], "visit_id": None}
        # re-verifying a document (after "Read again") replaces what was saved from it before
        replaced = 0
        for model, prefix in ((LabResult, "lab_result"), (Medication, "medication")):
            for old in db.scalars(select(model).where(model.document_id == doc.id)):
                for rec in db.scalars(select(NutritionRecommendation).where(
                        NutritionRecommendation.trigger_ref.like(f"{prefix}:{old.id}%"))):
                    rec.status = "dismissed"
                db.delete(old)
                replaced += 1
        if replaced:
            db.flush()
            self.t.tool("records.replace_previous", {"document_id": doc.id}, f"{replaced} earlier records replaced")

        for lr in data.get("lab_results", []) or []:
            if not lr.get("test_name") or lr.get("value") in (None, ""):
                continue
            num = _to_float(lr.get("value"))
            low, high = parse_range(lr.get("reference_range"))
            row = LabResult(family_id=doc.family_id, member_id=member.id, document_id=doc.id, test_name=lr["test_name"],
                            value_text=str(lr["value"]), value_num=num, unit=lr.get("unit"),
                            ref_low=low, ref_high=high, ref_text=lr.get("reference_range"),
                            flag=flag_against_range(num, low, high), taken_on=doc_date,
                            source="user_confirmed", verified=True)
            db.add(row)
            db.flush()
            created["lab_results"].append(row.id)

        visit = db.get(DoctorVisit, doc.visit_id) if doc.visit_id else None
        for m in data.get("medications", []) or []:
            if not m.get("name_as_written"):
                continue
            row = Medication(family_id=doc.family_id, member_id=member.id, document_id=doc.id, visit_id=doc.visit_id,
                             name_as_written=m["name_as_written"], generic_name=(m.get("generic_name") or None),
                             strength=m.get("strength"),
                             dosage_instructions=m.get("dosage_instructions") or m.get("instructions_original"),
                             instructions_english=m.get("instructions_english"), duration=m.get("duration"),
                             start_date=doc_date or date.today(), end_date=_to_date(m.get("end_date")),
                             prescribed_by=data.get("doctor_name"), source="user_confirmed", verified=True)
            db.add(row)
            db.flush()
            created["medications"].append(row.id)

        vital_names = {"bp": "Blood pressure", "pr": "Pulse", "pulse": "Pulse", "temp": "Temperature", "spo2": "SpO2",
                       "bsr": "Blood sugar (random)", "rr": "Respiratory rate"}
        vital_units = {"Blood pressure": "mmHg", "Pulse": "/min", "SpO2": "%", "Respiratory rate": "/min"}
        for v in data.get("vitals", []) or []:
            if not isinstance(v, dict) or not v.get("name") or not v.get("value"):
                continue
            name = vital_names.get(str(v["name"]).strip().lower().rstrip(":"), str(v["name"]).strip())
            row = LabResult(family_id=doc.family_id, member_id=member.id, document_id=doc.id, test_name=name,
                            value_text=str(v["value"]), value_num=None if "/" in str(v["value"]) else _to_float(v["value"]),
                            unit=v.get("unit") or vital_units.get(name), ref_text=None, flag="unknown",
                            taken_on=doc_date, source="user_confirmed", verified=True)
            db.add(row)
            db.flush()
            created["lab_results"].append(row.id)

        for d in data.get("diagnoses", []) or []:
            text = d.get("text") if isinstance(d, dict) else str(d)
            if not text:
                continue
            exists = db.scalar(select(MedicalCondition).where(MedicalCondition.person_key == mkey(member.id),
                                                              MedicalCondition.name.ilike(text)))
            if exists:
                continue
            row = MedicalCondition(family_id=doc.family_id, person_key=mkey(member.id), name=text,
                                   source="doctor_documented", verified=True, document_id=doc.id)
            db.add(row)
            db.flush()
            created["conditions"].append(row.id)

        if visit is not None:
            dx = [d.get("text") if isinstance(d, dict) else str(d) for d in data.get("diagnoses", []) or []]
            if dx and not visit.diagnosis:
                visit.diagnosis = "; ".join(x for x in dx if x)
            if data.get("instructions") and not visit.instructions:
                visit.instructions = data["instructions"]
            fu = _to_date(data.get("follow_up_date"))
            if fu and not visit.follow_up_date:
                visit.follow_up_date = fu
            created["visit_id"] = visit.id

        doc.doc_type = data.get("document_type") or doc.doc_type
        doc.status = "verified"
        db.flush()
        self.t.tool("records.store_verified", {"document_id": doc.id},
                    {k: (len(v) if isinstance(v, list) else v) for k, v in created.items()})
        return created


# ---------------------------------------------------------------- helpers
def _to_date(v) -> date | None:
    if not v:
        return None
    if isinstance(v, date):
        return v
    try:
        return datetime.fromisoformat(str(v)[:10]).date()
    except ValueError:
        return None


def _to_float(v) -> float | None:
    if v is None:
        return None
    m = re.search(r"-?\d+(?:\.\d+)?", str(v).replace(",", ""))
    return float(m.group()) if m else None


def parse_range(text: str | None) -> tuple[float | None, float | None]:
    """Parse a printed reference range: '30-100', '30 – 100', '< 200', '>40', 'up to 5.7'."""
    if not text:
        return None, None
    t = str(text).replace(",", "").replace("–", "-").replace("—", "-").lower()
    m = re.search(r"(-?\d+(?:\.\d+)?)\s*(?:-|to)\s*(-?\d+(?:\.\d+)?)", t)
    if m:
        return float(m.group(1)), float(m.group(2))
    m = re.search(r"(?:<|≤|less than|up to|below)\s*=?\s*(\d+(?:\.\d+)?)", t)
    if m:
        return None, float(m.group(1))
    m = re.search(r"(?:>|≥|more than|above|greater than)\s*=?\s*(\d+(?:\.\d+)?)", t)
    if m:
        return float(m.group(1)), None
    return None, None


def flag_against_range(value: float | None, low: float | None, high: float | None) -> str:
    """Compare to the PRINTED range only. No interpretation beyond that (PRD §10)."""
    if value is None or (low is None and high is None):
        return "unknown"
    if low is not None and value < low:
        return "low"
    if high is not None and value > high:
        return "high"
    return "in_range"


def utcnow() -> datetime:
    return datetime.now(timezone.utc)
