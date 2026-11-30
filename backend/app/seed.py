"""Seed reference master data and the fully synthetic demo family (PRD §11.1).

    python -m app.seed --demo        # (re)create the synthetic demo family + sample documents

All demo people, values and documents are SYNTHETIC and labelled as such.
"""
from __future__ import annotations

import argparse
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from .models import (Allergy, DietaryPreference, Doctor, DoctorVisit, Family, FamilyMember, FoodNutrient, LabResult,
                     MedicalCondition, Medication, MedicationNutrientInteraction, MedicineReference, Relationship, Relative,
                     Specialty, User)
from .reference_data import FOODS, INTERACTIONS, MEDICINE_BRANDS, SPECIALTIES

DEMO_EMAIL = "demo@family-health.test"
DEMO_PASSWORD = "DemoFamily2026!"  # synthetic demo account for local development only
DEMO_DOCS_DIR = Path(__file__).resolve().parent.parent / "demo_documents"
# synthetic sample documents offered in the app ("Use a sample document"); file name -> (label, member)
SAMPLE_DOCUMENTS = {
    "ahmed_vitamin_d_lab_report_SYNTHETIC.pdf": ("Lab report – low vitamin D", "Ahmed Khan"),
    "ahmed_prescription_SYNTHETIC.pdf": ("Prescription – metformin and omeprazole", "Ahmed Khan"),
    "ayesha_lipid_profile_SYNTHETIC.pdf": ("Lab report – cholesterol", "Ayesha Khan"),
}


def seed_reference_data(db: Session) -> None:
    if not db.scalar(select(Specialty.id).limit(1)):
        for cat, name, tests, conds in SPECIALTIES:
            db.add(Specialty(category=cat, name=name, relevant_tests=tests, relevant_conditions=conds))
    if not db.scalar(select(FoodNutrient.id).limit(1)):
        for food, group, nutrients, diet, allergens, min_age, note, src in FOODS:
            db.add(FoodNutrient(food=food, food_group=group, nutrients=nutrients, diet=diet, allergens=allergens,
                                min_age_months=min_age, child_safety_note=note, source=src))
    known = {b.lower() for b in db.scalars(select(MedicineReference.brand_name))}
    for brand, generic, cls in MEDICINE_BRANDS:  # add any brands missing from the master list
        if brand.lower() not in known:
            db.add(MedicineReference(brand_name=brand, generic_name=generic, drug_class=cls))
    if not db.scalar(select(MedicationNutrientInteraction.id).limit(1)):
        for r in INTERACTIONS:
            db.add(MedicationNutrientInteraction(**r))
    db.commit()


def _dt(d: date, h: int = 10) -> datetime:
    return datetime.combine(d, time(h, 0), tzinfo=timezone.utc)


def make_demo_documents() -> list[Path]:
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas

    DEMO_DOCS_DIR.mkdir(exist_ok=True)
    today = date.today()
    docs = {
        "ahmed_vitamin_d_lab_report_SYNTHETIC.pdf": [
            "SYNTHETIC DEMO DOCUMENT - NOT A REAL PATIENT", "City Diagnostic Lab (synthetic)", "Laboratory Report",
            "Patient: Ahmed Khan", f"Date: {(today - timedelta(days=3)).isoformat()}", "Referred by: Dr. Sara Malik", "",
            "Vitamin D (25-OH): 14 ng/mL (Ref: 30-100)", "Calcium: 9.1 mg/dL (Ref: 8.6-10.3)",
            "HbA1c: 7.1 % (Ref: 4.0-5.6)", "Hemoglobin: 14.2 g/dL (Ref: 13.0-17.0)"],
        "ahmed_prescription_SYNTHETIC.pdf": [
            "SYNTHETIC DEMO DOCUMENT - NOT A REAL PATIENT", "Hospital: Green Valley Clinic (synthetic)", "Prescription",
            "Patient: Ahmed Khan", "Doctor: Dr. Sara Malik", "Specialty: Endocrinologist",
            f"Date: {(today - timedelta(days=2)).isoformat()}", "Diagnosis: Vitamin D deficiency", "",
            "Rx: Glucophage 500 mg - 1 tablet twice daily after meals",
            "Rx: Risek 20 mg - 1 capsule before breakfast for 4 weeks",
            "Advice: Morning sunlight 15 minutes; repeat vitamin D test in 3 months",
            f"Follow-up: {(today + timedelta(days=90)).isoformat()}"],
        "ayesha_lipid_profile_SYNTHETIC.pdf": [
            "SYNTHETIC DEMO DOCUMENT - NOT A REAL PATIENT", "City Diagnostic Lab (synthetic)", "Laboratory Report",
            "Patient: Ayesha Khan", f"Date: {(today - timedelta(days=5)).isoformat()}", "Referred by: Dr. Imran Qureshi", "",
            "LDL Cholesterol: 152 mg/dL (Ref: < 130)", "HDL Cholesterol: 48 mg/dL (Ref: > 40)",
            "Triglycerides: 168 mg/dL (Ref: < 150)", "Potassium: 5.0 mmol/L (Ref: 3.5-5.1)"],
    }
    out = []
    for name, lines in docs.items():
        p = DEMO_DOCS_DIR / name
        c = canvas.Canvas(str(p), pagesize=A4)
        y = 800
        for i, line in enumerate(lines):
            c.setFont("Helvetica-Bold" if i < 3 else "Helvetica", 11)
            c.drawString(50, y, line)
            y -= 20
        c.setFont("Helvetica-Oblique", 8)
        c.drawString(50, 40, "Generated for the CareCircle hackathon demo. All values are synthetic.")
        c.save()
        out.append(p)
    return out


def delete_family(db: Session, fid: int) -> None:
    """Remove a family and every row it owns (dependents first)."""
    from .db import Base
    from .models import MealPlan, MealPlanItem

    for t in reversed(Base.metadata.sorted_tables):
        if t.name == MealPlanItem.__tablename__:
            db.execute(delete(t).where(t.c.meal_plan_id.in_(select(MealPlan.id).where(MealPlan.family_id == fid))))
        elif "family_id" in t.c and t.name != "families":
            db.execute(delete(t).where(t.c.family_id == fid))
    db.execute(delete(Family).where(Family.id == fid))
    db.commit()


VISITOR_DEMO_DOMAIN = "@visitor.carecircle.demo"


def seed_demo(db: Session, email: str = DEMO_EMAIL, password: str | None = DEMO_PASSWORD, quiet: bool = False) -> User:
    """Create the synthetic demo family for `email` (replacing an existing one). Returns the account owner."""
    import secrets

    from .agents.notification import preferences
    from .security import hash_password

    old = db.scalar(select(User).where(User.email == email))
    if old:
        delete_family(db, old.family_id)

    today = date.today()
    fam = Family(name="Khan Family (synthetic demo)", location_name="Lahore", latitude=31.5204, longitude=74.3587,
                 notification_email=None if email.endswith(VISITOR_DEMO_DOMAIN) else email, is_synthetic=True,
                 menu_day="sunday")
    db.add(fam)
    db.flush()
    owner = User(email=email, password_hash=hash_password(password or secrets.token_urlsafe(24)), full_name="Ahmed Khan",
                 family_id=fam.id)
    db.add(owner)

    def member(name, dob, gender, rel, **kw):
        m = FamilyMember(family_id=fam.id, full_name=name, date_of_birth=dob, gender=gender, relationship_label=rel,
                         is_synthetic=True, guardian_consent=True, **kw)
        db.add(m)
        db.flush()
        db.add(DietaryPreference(family_id=fam.id, member_id=m.id, diet_type="non_vegetarian", restrictions=["halal"]))
        return m

    def years_ago(y, m=3, d=12):
        return date(today.year - y, m, d)

    father = member("Ahmed Khan", years_ago(58, 5, 12) if (today.month, today.day) >= (5, 12) else years_ago(59, 5, 12),
                    "male", "self / father", blood_group="B+", height_cm=172, weight_kg=82, measured_on=today - timedelta(days=40),
                    emergency_contact="Ayesha Khan (wife)")
    mother = member("Ayesha Khan", years_ago(52, 2, 20) if (today.month, today.day) >= (2, 20) else years_ago(53, 2, 20),
                    "female", "mother / spouse", blood_group="A+", height_cm=160, weight_kg=68, measured_on=today - timedelta(days=100))
    son = member("Bilal Khan", years_ago(5, 6, 3) if (today.month, today.day) >= (6, 3) else years_ago(6, 6, 3),
                 "male", "son", blood_group="B+")
    daughter = member("Zara Khan", today - timedelta(days=365 + 19), "female", "daughter")

    rel = {}
    for key, name, gender, living, by in [("gf_p", "Rashid Khan", "male", False, 1940), ("gm_p", "Naseem Khan", "female", True, 1946),
                                          ("gf_m", "Mahmood Ali", "male", False, 1945), ("gm_m", "Farida Ali", "female", True, 1950)]:
        r = Relative(family_id=fam.id, full_name=name + " (synthetic)", gender=gender, is_living=living, birth_year=by)
        db.add(r)
        db.flush()
        rel[key] = f"r:{r.id}"
    F, M, S, D = (f"m:{x.id}" for x in (father, mother, son, daughter))
    edges = [("parent", rel["gf_p"], F), ("parent", rel["gm_p"], F), ("parent", rel["gf_m"], M), ("parent", rel["gm_m"], M),
             ("parent", F, S), ("parent", M, S), ("parent", F, D), ("parent", M, D),
             ("spouse", F, M), ("spouse", rel["gf_p"], rel["gm_p"]), ("spouse", rel["gf_m"], rel["gm_m"])]
    for kind, a, b in edges:
        db.add(Relationship(family_id=fam.id, kind=kind, from_key=a, to_key=b))

    conds = [(F, "Type 2 diabetes", 50, "doctor_documented"), (M, "Hypertension", 45, "doctor_documented"),
             (rel["gf_p"], "Type 2 diabetes", 50, "user_reported"), (rel["gf_p"], "Hypertension", 55, "user_reported"),
             (rel["gf_m"], "Hypertension", 48, "user_reported"), (rel["gf_m"], "Heart attack", 60, "user_reported"),
             (rel["gm_m"], "Hypothyroidism", 40, "user_reported")]
    for key, name, onset, src in conds:
        db.add(MedicalCondition(family_id=fam.id, person_key=key, name=name, onset_age=onset, source=src,
                                verified=src != "user_reported"))

    db.add(Allergy(family_id=fam.id, member_id=son.id, allergen="Peanuts", category="food", severity="severe",
                   reaction="Hives and lip swelling (synthetic)"))
    db.add(Allergy(family_id=fam.id, member_id=father.id, allergen="Penicillin", category="medicine", severity="moderate",
                   reaction="Rash (synthetic)"))

    sp = {s.name: s.id for s in db.scalars(select(Specialty))}
    for name, s in [("Dr. Sara Malik", "Endocrinologist"), ("Dr. Imran Qureshi", "Cardiologist"), ("Dr. Hina Shah", "Pediatrician")]:
        db.add(Doctor(family_id=fam.id, name=name, specialty_id=sp[s]))

    # Mother: earlier cardiology visit with an open follow-up, an upcoming visit tomorrow, BP medicine
    past = DoctorVisit(family_id=fam.id, member_id=mother.id, visit_date=_dt(today - timedelta(days=106)),
                       doctor_name="Dr. Imran Qureshi", specialty_id=sp["Cardiologist"], hospital="Heart Care Clinic (synthetic)",
                       reason="Blood pressure review", diagnosis="Hypertension",
                       instructions="Continue losartan; reduce salt; check BP at home twice a week",
                       follow_up_date=today + timedelta(days=1), status="completed")
    db.add(past)
    db.flush()
    db.add(DoctorVisit(family_id=fam.id, member_id=mother.id, visit_date=_dt(today + timedelta(days=1)),
                       doctor_name="Dr. Imran Qureshi", specialty_id=sp["Cardiologist"], hospital="Heart Care Clinic (synthetic)",
                       reason="Blood-pressure follow-up; occasional morning headaches", symptoms_since="2 weeks",
                       status="upcoming"))
    db.add(Medication(family_id=fam.id, member_id=mother.id, visit_id=past.id, name_as_written="Cozaar", generic_name="losartan",
                      strength="50 mg", dosage_instructions="1 tablet once daily in the morning",
                      start_date=today - timedelta(days=400), prescribed_by="Dr. Imran Qureshi", reminder_times=["08:00"],
                      user_notes="Mild dizziness when standing up quickly (logged by user)", source="user_confirmed", verified=True))
    for name, val, num, unit, lo, hi, ref, flag, days in [
        ("LDL Cholesterol", "126", 126, "mg/dL", None, 130, "< 130", "in_range", 300),
        ("Potassium", "4.6", 4.6, "mmol/L", 3.5, 5.1, "3.5-5.1", "in_range", 110),
        ("Creatinine", "0.9", 0.9, "mg/dL", 0.6, 1.1, "0.6-1.1", "in_range", 110)]:
        db.add(LabResult(family_id=fam.id, member_id=mother.id, test_name=name, value_text=val, value_num=num, unit=unit,
                         ref_low=lo, ref_high=hi, ref_text=ref, flag=flag, taken_on=today - timedelta(days=days),
                         source="user_confirmed", verified=True))
    # Father: older HbA1c so the new report shows a trend
    db.add(LabResult(family_id=fam.id, member_id=father.id, test_name="HbA1c", value_text="7.4", value_num=7.4, unit="%",
                     ref_low=4.0, ref_high=5.6, ref_text="4.0-5.6", flag="high", taken_on=today - timedelta(days=190),
                     source="user_confirmed", verified=True))
    db.add(DoctorVisit(family_id=fam.id, member_id=father.id, visit_date=_dt(today - timedelta(days=190)),
                       doctor_name="Dr. Sara Malik", specialty_id=sp["Endocrinologist"], diagnosis="Type 2 diabetes",
                       instructions="Diet control, walk 30 minutes daily", status="completed"))
    # Son: routine pediatric visit next week. Daughter: vaccination reminder via preventive schedule.
    db.add(DoctorVisit(family_id=fam.id, member_id=son.id, visit_date=_dt(today + timedelta(days=6), 16),
                       doctor_name="Dr. Hina Shah", specialty_id=sp["Pediatrician"], reason="Routine check-up",
                       status="upcoming"))
    db.flush()
    preferences(db, fam.id)
    db.commit()
    if not all((DEMO_DOCS_DIR / n).exists() for n in SAMPLE_DOCUMENTS):
        make_demo_documents()
    if not quiet:
        print(f"Demo family created. Sign in with {email} (password in app/seed.py). Sample documents: {DEMO_DOCS_DIR}")
    return owner


def cleanup_visitor_demos(db: Session, older_than_hours: int) -> int:
    """Delete visitor demo families older than the limit. Returns how many were removed."""
    from datetime import datetime, timezone
    cutoff = datetime.now(timezone.utc) - timedelta(hours=older_than_hours)
    old = list(db.scalars(select(User).where(User.email.like(f"%{VISITOR_DEMO_DOMAIN}"), User.created_at < cutoff)))
    for u in old:
        delete_family(db, u.family_id)
    return len(old)


if __name__ == "__main__":
    from .db import Base, SessionLocal, engine

    ap = argparse.ArgumentParser()
    ap.add_argument("--demo", action="store_true")
    ap.add_argument("--reset-db", action="store_true", help="drop and recreate all tables first (DESTROYS DATA)")
    a = ap.parse_args()
    if a.reset_db:
        Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    from .main import migrate
    migrate()
    with SessionLocal() as s:
        seed_reference_data(s)
        if a.demo:
            seed_demo(s)
