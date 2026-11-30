"""Database schema (PRD §9). Every family-owned row carries family_id for isolation.

People on the family tree are either app members (family_members) or non-member relatives
(relatives). Both are addressed with a "person key": "m:<id>" or "r:<id>".
"""
from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import (JSON, Boolean, Date, DateTime, Float, ForeignKey, Integer, LargeBinary, String, Text,
                        UniqueConstraint, func)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base


def _now() -> Mapped[datetime]:
    return mapped_column(DateTime(timezone=True), server_default=func.now())


# ---------------------------------------------------------------- accounts & family
class Family(Base):
    __tablename__ = "families"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    cuisine: Mapped[str] = mapped_column(String(120), default="Pakistani / South Asian home cooking")
    weekly_budget: Mapped[str | None] = mapped_column(String(80))
    menu_day: Mapped[str] = mapped_column(String(12), default="sunday")
    location_name: Mapped[str | None] = mapped_column(String(120))
    latitude: Mapped[float | None] = mapped_column(Float)
    longitude: Mapped[float | None] = mapped_column(Float)
    notification_email: Mapped[str | None] = mapped_column(String(200))
    is_synthetic: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = _now()


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(200), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(200))
    full_name: Mapped[str] = mapped_column(String(200))
    family_id: Mapped[int] = mapped_column(ForeignKey("families.id"))
    created_at: Mapped[datetime] = _now()


class FamilyMember(Base):
    __tablename__ = "family_members"
    id: Mapped[int] = mapped_column(primary_key=True)
    family_id: Mapped[int] = mapped_column(ForeignKey("families.id"), index=True)
    full_name: Mapped[str] = mapped_column(String(200))
    date_of_birth: Mapped[date | None] = mapped_column(Date)
    gender: Mapped[str | None] = mapped_column(String(20))
    relationship_label: Mapped[str] = mapped_column(String(40))  # father, mother, son ... (to account owner)
    blood_group: Mapped[str | None] = mapped_column(String(5))
    height_cm: Mapped[float | None] = mapped_column(Float)
    weight_kg: Mapped[float | None] = mapped_column(Float)
    measured_on: Mapped[date | None] = mapped_column(Date)
    emergency_contact: Mapped[str | None] = mapped_column(String(200))
    lives_in_household: Mapped[bool] = mapped_column(Boolean, default=True)
    guardian_consent: Mapped[bool] = mapped_column(Boolean, default=False)
    is_synthetic: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = _now()


class Relative(Base):
    """Relative on the tree who is not an app member (e.g. grandparents, deceased relatives)."""
    __tablename__ = "relatives"
    id: Mapped[int] = mapped_column(primary_key=True)
    family_id: Mapped[int] = mapped_column(ForeignKey("families.id"), index=True)
    full_name: Mapped[str] = mapped_column(String(200))
    gender: Mapped[str | None] = mapped_column(String(20))
    is_living: Mapped[bool] = mapped_column(Boolean, default=True)
    birth_year: Mapped[int | None] = mapped_column(Integer)
    notes: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = _now()


class Relationship(Base):
    """Tree edge. kind=parent: from_key is a parent of to_key. kind=spouse: partners (not blood)."""
    __tablename__ = "relationships"
    __table_args__ = (UniqueConstraint("family_id", "kind", "from_key", "to_key"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    family_id: Mapped[int] = mapped_column(ForeignKey("families.id"), index=True)
    kind: Mapped[str] = mapped_column(String(10))  # parent | spouse
    from_key: Mapped[str] = mapped_column(String(20))
    to_key: Mapped[str] = mapped_column(String(20))


# ---------------------------------------------------------------- clinical data
class MedicalCondition(Base):
    """Condition of a member or of a relative (family history). person_key = m:<id> | r:<id>."""
    __tablename__ = "medical_conditions"
    id: Mapped[int] = mapped_column(primary_key=True)
    family_id: Mapped[int] = mapped_column(ForeignKey("families.id"), index=True)
    person_key: Mapped[str] = mapped_column(String(20), index=True)
    name: Mapped[str] = mapped_column(String(200))
    onset_age: Mapped[int | None] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(20), default="active")  # active | resolved
    source: Mapped[str] = mapped_column(String(30), default="user_reported")  # doctor_documented | user_reported | extracted | user_confirmed
    verified: Mapped[bool] = mapped_column(Boolean, default=False)
    document_id: Mapped[int | None] = mapped_column(ForeignKey("medical_documents.id"))
    notes: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = _now()


class Allergy(Base):
    __tablename__ = "allergies"
    id: Mapped[int] = mapped_column(primary_key=True)
    family_id: Mapped[int] = mapped_column(ForeignKey("families.id"), index=True)
    member_id: Mapped[int] = mapped_column(ForeignKey("family_members.id", ondelete="CASCADE"), index=True)
    allergen: Mapped[str] = mapped_column(String(120))
    category: Mapped[str] = mapped_column(String(20), default="food")  # food | medicine | other
    reaction: Mapped[str | None] = mapped_column(String(200))
    severity: Mapped[str] = mapped_column(String(10), default="moderate")  # mild | moderate | severe
    source: Mapped[str] = mapped_column(String(30), default="user_reported")


class DietaryPreference(Base):
    __tablename__ = "dietary_preferences"
    id: Mapped[int] = mapped_column(primary_key=True)
    family_id: Mapped[int] = mapped_column(ForeignKey("families.id"), index=True)
    member_id: Mapped[int] = mapped_column(ForeignKey("family_members.id", ondelete="CASCADE"), unique=True)
    diet_type: Mapped[str] = mapped_column(String(20), default="non_vegetarian")  # vegetarian | eggetarian | non_vegetarian
    restrictions: Mapped[list] = mapped_column(JSON, default=list)  # e.g. ["no beef", "halal"]
    organic_preference: Mapped[bool] = mapped_column(Boolean, default=False)


class Specialty(Base):
    __tablename__ = "specialties"
    id: Mapped[int] = mapped_column(primary_key=True)
    category: Mapped[str] = mapped_column(String(60))
    name: Mapped[str] = mapped_column(String(80), unique=True)
    relevant_tests: Mapped[list] = mapped_column(JSON, default=list)  # lowercase keywords
    relevant_conditions: Mapped[list] = mapped_column(JSON, default=list)
    active: Mapped[bool] = mapped_column(Boolean, default=True)


class Doctor(Base):
    __tablename__ = "doctors"
    id: Mapped[int] = mapped_column(primary_key=True)
    family_id: Mapped[int] = mapped_column(ForeignKey("families.id"), index=True)
    name: Mapped[str] = mapped_column(String(200))
    specialty_id: Mapped[int | None] = mapped_column(ForeignKey("specialties.id"))
    clinic: Mapped[str | None] = mapped_column(String(200))


class DoctorVisit(Base):
    __tablename__ = "doctor_visits"
    id: Mapped[int] = mapped_column(primary_key=True)
    family_id: Mapped[int] = mapped_column(ForeignKey("families.id"), index=True)
    member_id: Mapped[int] = mapped_column(ForeignKey("family_members.id", ondelete="CASCADE"), index=True)
    visit_date: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    doctor_id: Mapped[int | None] = mapped_column(ForeignKey("doctors.id"))
    doctor_name: Mapped[str | None] = mapped_column(String(200))
    specialty_id: Mapped[int | None] = mapped_column(ForeignKey("specialties.id"))
    hospital: Mapped[str | None] = mapped_column(String(200))
    reason: Mapped[str | None] = mapped_column(Text)
    symptoms_since: Mapped[str | None] = mapped_column(String(80))
    diagnosis: Mapped[str | None] = mapped_column(Text)  # only as documented by doctor
    instructions: Mapped[str | None] = mapped_column(Text)
    follow_up_date: Mapped[date | None] = mapped_column(Date)
    follow_up_done: Mapped[bool] = mapped_column(Boolean, default=False)
    notes: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(15), default="upcoming")  # upcoming | completed | cancelled
    created_at: Mapped[datetime] = _now()

    specialty: Mapped[Specialty | None] = relationship(lazy="joined")


class MedicalDocument(Base):
    __tablename__ = "medical_documents"
    id: Mapped[int] = mapped_column(primary_key=True)
    family_id: Mapped[int] = mapped_column(ForeignKey("families.id"), index=True)
    member_id: Mapped[int] = mapped_column(ForeignKey("family_members.id", ondelete="CASCADE"), index=True)
    visit_id: Mapped[int | None] = mapped_column(ForeignKey("doctor_visits.id"))
    doc_type: Mapped[str] = mapped_column(String(30), default="unknown")  # prescription | lab_report | imaging | other
    filename: Mapped[str] = mapped_column(String(255))
    storage_path: Mapped[str] = mapped_column(String(500))
    mime_type: Mapped[str] = mapped_column(String(100))
    size_bytes: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(20), default="uploaded")  # uploaded | extracting | needs_review | verified | failed
    is_synthetic: Mapped[bool] = mapped_column(Boolean, default=False)
    uploaded_at: Mapped[datetime] = _now()


class ExtractedMedicalData(Base):
    __tablename__ = "extracted_medical_data"
    id: Mapped[int] = mapped_column(primary_key=True)
    family_id: Mapped[int] = mapped_column(ForeignKey("families.id"), index=True)
    document_id: Mapped[int] = mapped_column(ForeignKey("medical_documents.id", ondelete="CASCADE"), index=True)
    payload: Mapped[dict] = mapped_column(JSON)  # as extracted by the AI
    verified_payload: Mapped[dict | None] = mapped_column(JSON)  # after user review
    overall_confidence: Mapped[float | None] = mapped_column(Float)
    model: Mapped[str | None] = mapped_column(String(80))
    status: Mapped[str] = mapped_column(String(20), default="pending_review")  # pending_review | verified | rejected
    created_at: Mapped[datetime] = _now()
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class LabResult(Base):
    __tablename__ = "lab_results"
    id: Mapped[int] = mapped_column(primary_key=True)
    family_id: Mapped[int] = mapped_column(ForeignKey("families.id"), index=True)
    member_id: Mapped[int] = mapped_column(ForeignKey("family_members.id", ondelete="CASCADE"), index=True)
    document_id: Mapped[int | None] = mapped_column(ForeignKey("medical_documents.id"))
    test_name: Mapped[str] = mapped_column(String(200))
    value_text: Mapped[str] = mapped_column(String(80))
    value_num: Mapped[float | None] = mapped_column(Float)
    unit: Mapped[str | None] = mapped_column(String(40))
    ref_low: Mapped[float | None] = mapped_column(Float)
    ref_high: Mapped[float | None] = mapped_column(Float)
    ref_text: Mapped[str | None] = mapped_column(String(120))
    flag: Mapped[str] = mapped_column(String(10), default="unknown")  # low | high | in_range | unknown
    taken_on: Mapped[date | None] = mapped_column(Date)
    source: Mapped[str] = mapped_column(String(30), default="extracted")
    verified: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = _now()


class Medication(Base):
    __tablename__ = "medications"
    id: Mapped[int] = mapped_column(primary_key=True)
    family_id: Mapped[int] = mapped_column(ForeignKey("families.id"), index=True)
    member_id: Mapped[int] = mapped_column(ForeignKey("family_members.id", ondelete="CASCADE"), index=True)
    document_id: Mapped[int | None] = mapped_column(ForeignKey("medical_documents.id"))
    visit_id: Mapped[int | None] = mapped_column(ForeignKey("doctor_visits.id"))
    name_as_written: Mapped[str] = mapped_column(String(200))
    generic_name: Mapped[str | None] = mapped_column(String(200))
    strength: Mapped[str | None] = mapped_column(String(80))
    dosage_instructions: Mapped[str | None] = mapped_column(Text)  # exactly as written (may be Urdu)
    instructions_english: Mapped[str | None] = mapped_column(Text)  # translation, labelled as such in the UI
    duration: Mapped[str | None] = mapped_column(String(80))
    start_date: Mapped[date | None] = mapped_column(Date)
    end_date: Mapped[date | None] = mapped_column(Date)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    prescribed_by: Mapped[str | None] = mapped_column(String(200))
    reminder_times: Mapped[list] = mapped_column(JSON, default=list)  # user-entered "08:00"
    user_notes: Mapped[str | None] = mapped_column(Text)  # side effects / problems the member logged
    source: Mapped[str] = mapped_column(String(30), default="extracted")
    verified: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = _now()


# ---------------------------------------------------------------- reference master data
class MedicineReference(Base):
    __tablename__ = "medicine_reference"
    id: Mapped[int] = mapped_column(primary_key=True)
    brand_name: Mapped[str] = mapped_column(String(120), index=True)
    generic_name: Mapped[str] = mapped_column(String(120), index=True)
    drug_class: Mapped[str | None] = mapped_column(String(120))


class MedicationNutrientInteraction(Base):
    __tablename__ = "medication_nutrient_interactions"
    id: Mapped[int] = mapped_column(primary_key=True)
    match_terms: Mapped[list] = mapped_column(JSON)  # lowercase generic names / class words that match
    label: Mapped[str] = mapped_column(String(160))  # e.g. "Metformin"
    kind: Mapped[str] = mapped_column(String(20))  # depletes | raises | keep_steady | timing | avoid_food
    nutrients: Mapped[list] = mapped_column(JSON, default=list)
    effect: Mapped[str] = mapped_column(Text)
    guidance: Mapped[str] = mapped_column(Text)
    foods_avoid: Mapped[list] = mapped_column(JSON, default=list)
    blocked_by_conditions: Mapped[list] = mapped_column(JSON, default=list)  # e.g. ["kidney"]
    blocked_by_medicines: Mapped[list] = mapped_column(JSON, default=list)
    clinician_review: Mapped[bool] = mapped_column(Boolean, default=False)
    visit_question: Mapped[str | None] = mapped_column(Text)
    source_citation: Mapped[str] = mapped_column(Text)
    reviewed_on: Mapped[date | None] = mapped_column(Date)


class FoodNutrient(Base):
    __tablename__ = "food_nutrients"
    id: Mapped[int] = mapped_column(primary_key=True)
    food: Mapped[str] = mapped_column(String(120), unique=True)
    food_group: Mapped[str] = mapped_column(String(30))  # fruits | vegetables | nuts_seeds | animal | grains_legumes
    nutrients: Mapped[list] = mapped_column(JSON)  # nutrient keys this food is a notable source of
    diet: Mapped[str] = mapped_column(String(20))  # vegetarian | eggetarian | non_vegetarian
    allergens: Mapped[list] = mapped_column(JSON, default=list)  # e.g. ["tree nuts", "milk"]
    min_age_months: Mapped[int] = mapped_column(Integer, default=6)
    child_safety_note: Mapped[str | None] = mapped_column(String(200))
    source: Mapped[str] = mapped_column(String(200))


# ---------------------------------------------------------------- AI outputs
class NutritionRecommendation(Base):
    __tablename__ = "nutrition_recommendations"
    id: Mapped[int] = mapped_column(primary_key=True)
    family_id: Mapped[int] = mapped_column(ForeignKey("families.id"), index=True)
    member_id: Mapped[int] = mapped_column(ForeignKey("family_members.id", ondelete="CASCADE"), index=True)
    trigger: Mapped[str] = mapped_column(String(20))  # lab_result | medication | manual
    trigger_ref: Mapped[str | None] = mapped_column(String(60))
    title: Mapped[str] = mapped_column(String(200))
    content: Mapped[dict] = mapped_column(JSON)
    clinician_review: Mapped[bool] = mapped_column(Boolean, default=False)
    validation: Mapped[dict | None] = mapped_column(JSON)
    status: Mapped[str] = mapped_column(String(15), default="active")  # active | dismissed | blocked
    agent_run_id: Mapped[int | None] = mapped_column(ForeignKey("agent_runs.id"))
    created_at: Mapped[datetime] = _now()


class VisitBrief(Base):
    __tablename__ = "visit_briefs"
    id: Mapped[int] = mapped_column(primary_key=True)
    family_id: Mapped[int] = mapped_column(ForeignKey("families.id"), index=True)
    member_id: Mapped[int] = mapped_column(ForeignKey("family_members.id", ondelete="CASCADE"), index=True)
    visit_id: Mapped[int | None] = mapped_column(ForeignKey("doctor_visits.id", ondelete="SET NULL"))
    specialty_id: Mapped[int | None] = mapped_column(ForeignKey("specialties.id"))
    version: Mapped[int] = mapped_column(Integer, default=1)
    content: Mapped[dict] = mapped_column(JSON)
    validation: Mapped[dict | None] = mapped_column(JSON)
    agent_run_id: Mapped[int | None] = mapped_column(ForeignKey("agent_runs.id"))
    created_at: Mapped[datetime] = _now()


class VisitDiscussionPoint(Base):
    __tablename__ = "visit_discussion_points"
    id: Mapped[int] = mapped_column(primary_key=True)
    family_id: Mapped[int] = mapped_column(ForeignKey("families.id"), index=True)
    brief_id: Mapped[int] = mapped_column(ForeignKey("visit_briefs.id", ondelete="CASCADE"), index=True)
    member_id: Mapped[int] = mapped_column(ForeignKey("family_members.id", ondelete="CASCADE"), index=True)
    visit_id: Mapped[int | None] = mapped_column(ForeignKey("doctor_visits.id", ondelete="SET NULL"))
    text: Mapped[str] = mapped_column(Text)
    origin_rule: Mapped[str] = mapped_column(String(40))
    priority: Mapped[int] = mapped_column(Integer, default=2)  # 1 high .. 3 low
    source_ref: Mapped[str | None] = mapped_column(String(80))  # e.g. lab_result:12
    sort_order: Mapped[int] = mapped_column(Integer, default=0)
    removed: Mapped[bool] = mapped_column(Boolean, default=False)
    user_added: Mapped[bool] = mapped_column(Boolean, default=False)
    discussed: Mapped[bool | None] = mapped_column(Boolean)
    doctor_answer: Mapped[str | None] = mapped_column(Text)
    carried_from_id: Mapped[int | None] = mapped_column(ForeignKey("visit_discussion_points.id", ondelete="SET NULL"))


class MealPlan(Base):
    __tablename__ = "meal_plans"
    id: Mapped[int] = mapped_column(primary_key=True)
    family_id: Mapped[int] = mapped_column(ForeignKey("families.id"), index=True)
    week_start: Mapped[date] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(15), default="active")  # active | archived
    content: Mapped[dict] = mapped_column(JSON)  # adjustments, grocery_list, nutrients per day, excluded foods
    validation: Mapped[dict | None] = mapped_column(JSON)
    shared_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    agent_run_id: Mapped[int | None] = mapped_column(ForeignKey("agent_runs.id"))
    created_at: Mapped[datetime] = _now()


class MealPlanItem(Base):
    __tablename__ = "meal_plan_items"
    id: Mapped[int] = mapped_column(primary_key=True)
    meal_plan_id: Mapped[int] = mapped_column(ForeignKey("meal_plans.id", ondelete="CASCADE"), index=True)
    day_index: Mapped[int] = mapped_column(Integer)  # 0..6
    meal: Mapped[str] = mapped_column(String(15))  # breakfast | lunch | dinner | snack
    dish: Mapped[str] = mapped_column(String(200))
    ingredients: Mapped[list] = mapped_column(JSON, default=list)
    food_groups: Mapped[list] = mapped_column(JSON, default=list)
    cooked: Mapped[bool] = mapped_column(Boolean, default=False)


class Reminder(Base):
    """User-configured reminders: wellness, hydration, medication times."""
    __tablename__ = "reminders"
    id: Mapped[int] = mapped_column(primary_key=True)
    family_id: Mapped[int] = mapped_column(ForeignKey("families.id"), index=True)
    member_id: Mapped[int | None] = mapped_column(ForeignKey("family_members.id", ondelete="CASCADE"))
    kind: Mapped[str] = mapped_column(String(20))  # wellness | hydration | medication
    title: Mapped[str] = mapped_column(String(200))
    time_of_day: Mapped[str] = mapped_column(String(5), default="08:00")
    active: Mapped[bool] = mapped_column(Boolean, default=True)


class HealthNotification(Base):
    __tablename__ = "health_notifications"
    id: Mapped[int] = mapped_column(primary_key=True)
    family_id: Mapped[int] = mapped_column(ForeignKey("families.id"), index=True)
    member_id: Mapped[int | None] = mapped_column(ForeignKey("family_members.id", ondelete="CASCADE"))
    category: Mapped[str] = mapped_column(String(30))
    title: Mapped[str] = mapped_column(String(200))
    body: Mapped[str] = mapped_column(Text)
    link: Mapped[str | None] = mapped_column(String(200))
    dedupe_key: Mapped[str | None] = mapped_column(String(160), index=True)
    status: Mapped[str] = mapped_column(String(10), default="pending")  # pending | sent | failed | blocked
    channels: Mapped[list] = mapped_column(JSON, default=list)
    delivery_log: Mapped[list] = mapped_column(JSON, default=list)
    read: Mapped[bool] = mapped_column(Boolean, default=False)
    agent_run_id: Mapped[int | None] = mapped_column(ForeignKey("agent_runs.id"))
    created_at: Mapped[datetime] = _now()
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class NotificationPreference(Base):
    __tablename__ = "notification_preferences"
    __table_args__ = (UniqueConstraint("family_id", "category"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    family_id: Mapped[int] = mapped_column(ForeignKey("families.id"), index=True)
    category: Mapped[str] = mapped_column(String(30))
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    in_app: Mapped[bool] = mapped_column(Boolean, default=True)
    email: Mapped[bool] = mapped_column(Boolean, default=False)


# ---------------------------------------------------------------- observability
class AgentRun(Base):
    __tablename__ = "agent_runs"
    id: Mapped[int] = mapped_column(primary_key=True)
    family_id: Mapped[int | None] = mapped_column(ForeignKey("families.id"), index=True)
    workflow: Mapped[str] = mapped_column(String(40))
    workflow_run: Mapped[str] = mapped_column(String(40), index=True)  # groups the agents of one workflow execution
    agent: Mapped[str] = mapped_column(String(30))
    status: Mapped[str] = mapped_column(String(12), default="running")  # running | succeeded | failed | skipped
    model: Mapped[str | None] = mapped_column(String(80))
    input_summary: Mapped[str | None] = mapped_column(Text)
    output_summary: Mapped[str | None] = mapped_column(Text)
    tool_trace: Mapped[list] = mapped_column(JSON, default=list)
    tokens_in: Mapped[int] = mapped_column(Integer, default=0)
    tokens_out: Mapped[int] = mapped_column(Integer, default=0)
    latency_ms: Mapped[int] = mapped_column(Integer, default=0)
    error: Mapped[str | None] = mapped_column(Text)
    started_at: Mapped[datetime] = _now()
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Job(Base):
    """A long agent workflow the browser is waiting for (see app/jobs.py)."""
    __tablename__ = "jobs"
    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    family_id: Mapped[int] = mapped_column(ForeignKey("families.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(30))
    status: Mapped[str] = mapped_column(String(10), default="running")  # running | done | failed
    result: Mapped[dict | None] = mapped_column(JSON)
    error: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = _now()
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class StoredFile(Base):
    """Uploaded document bytes when STORAGE_PROVIDER=db (serverless hosts have no lasting disk)."""
    __tablename__ = "stored_files"
    path: Mapped[str] = mapped_column(String(500), primary_key=True)
    family_id: Mapped[int] = mapped_column(ForeignKey("families.id", ondelete="CASCADE"), index=True)
    data: Mapped[bytes] = mapped_column(LargeBinary)
    created_at: Mapped[datetime] = _now()


class AuditLog(Base):
    __tablename__ = "audit_logs"
    id: Mapped[int] = mapped_column(primary_key=True)
    family_id: Mapped[int | None] = mapped_column(ForeignKey("families.id"), index=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    action: Mapped[str] = mapped_column(String(40))
    entity: Mapped[str] = mapped_column(String(40))
    entity_id: Mapped[str | None] = mapped_column(String(40))
    detail: Mapped[dict | None] = mapped_column(JSON)
    created_at: Mapped[datetime] = _now()
