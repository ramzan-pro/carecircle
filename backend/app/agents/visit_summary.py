"""Visit Summary Agent (PRD §3.4): builds the pre-visit brief and discussion checklist from recorded data only."""
from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..llm import LLMError, complete_json
from ..models import DoctorVisit, FamilyMember, VisitBrief, VisitDiscussionPoint
from .base import RunTracker
from .records import MedicalRecordsAgent

OVERVIEW_SYSTEM = """You write a 2-3 sentence factual overview at the top of a patient's pre-visit summary.
Use ONLY the facts given. Do not diagnose, interpret results, predict illness or give advice.
Return JSON: {"overview": str}"""

DISCLAIMER = ("This summary is prepared from records saved in CareCircle. It is not a diagnosis. "
              "Each item shows where it came from. Please confirm details with your doctor.")


def _fmt_value(r: dict) -> str:
    return f"{r['value']} {r['unit'] or ''}".strip()


class VisitSummaryAgent:
    name = "visit_summary"

    def __init__(self, db: Session, t: RunTracker):
        self.db, self.t = db, t

    def build(self, member: FamilyMember, records: MedicalRecordsAgent, visit: DoctorVisit | None,
              specialty_id: int | None, doctor_name: str | None, med_guidance: list[dict],
              preventive_items: list[dict]) -> dict:
        sp = records.specialty(specialty_id)
        tests = sp.relevant_tests if sp and sp.relevant_tests else None
        cond_kw = sp.relevant_conditions if sp and sp.relevant_conditions else None

        snap = records.member_snapshot(member)
        meds = records.active_medications(member.id)
        results = records.lab_results(member.id, keywords=tests)
        prev = records.visits(member.id, specialty_id=specialty_id) or records.visits(member.id)
        followups = records.open_followups(member.id)
        carried = records.carried_points(member.id)
        fh_all = records.family_history(member.family_id, member.id)
        fh = [f for f in fh_all if f["degree"] == 1 or not cond_kw or any(k in f["condition"].lower() for k in cond_kw)]
        last_visit_dt = self.db.scalar(select(func.max(DoctorVisit.visit_date)).where(
            DoctorVisit.member_id == member.id, DoctorVisit.status == "completed"))
        changes = records.changes_since(member.id, last_visit_dt)

        points: list[dict] = []

        def add(text, rule, priority, ref=None):
            if not any(p["text"] == text for p in points):
                points.append({"text": text, "origin_rule": rule, "priority": priority, "source_ref": ref})

        if visit and visit.reason:
            add(f"Describe the reason for this visit: {visit.reason}"
                + (f" (since {visit.symptoms_since})" if visit.symptoms_since else "") + ".", "symptoms", 1, f"visit:{visit.id}")
        for p in carried:
            add(p.text, "carried_forward", min(p.priority, 2), f"point:{p.id}")
        for f in followups:
            add(f"A follow-up from the {f['specialty'] or ''} visit with {f['doctor'] or 'the doctor'} was due on "
                f"{f['follow_up_date']}" + (f" ({f['instructions']})" if f["instructions"] else "")
                + ". Ask what still needs to be done.", "open_follow_up", 1, f"visit:{f['visit_id']}")
        for r in results:
            if r["flag"] in ("low", "high"):
                add(f"{r['test_name']} was {_fmt_value(r)} on {r['date'] or 'the last test'}; the printed reference range is "
                    f"{r['ref']}, so it is marked {r['flag']}. Ask what this means and whether it should be re-checked.",
                    "out_of_range_result", 1, f"lab_result:{r['id']}")
            elif r["previous"] and r["value_num"] is not None and r["trend"] in ("up", "down"):
                try:
                    prev_num = float(str(r["previous"]["value"]).split()[0])
                    if prev_num and abs(r["value_num"] - prev_num) / abs(prev_num) >= 0.2:
                        add(f"{r['test_name']} changed from {r['previous']['value']} to {_fmt_value(r)}. Ask whether this change matters.",
                            "result_change", 2, f"lab_result:{r['id']}")
                except ValueError:
                    pass
        for m in meds:
            if m.user_notes:
                add(f"Problem noted while taking {m.name_as_written}: {m.user_notes}. Ask whether it could be related.",
                    "medicine_problem", 1, f"medication:{m.id}")
        for g in med_guidance:
            if g.get("visit_question") and g.get("status") in ("guidance", "needs_doctor"):
                add(g["visit_question"], "medicine_nutrient", 2, f"medication:{g['medication_id']}")
        others = [m for m in meds if m.prescribed_by and doctor_name and doctor_name.lower() not in m.prescribed_by.lower()]
        if others:
            add("Tell the doctor about medicines prescribed by other doctors: "
                + "; ".join(f"{m.name_as_written} (by {m.prescribed_by})" for m in others) + ".",
                "other_doctor_medicines", 2, None)
        by_rel: dict[str, list[dict]] = {}
        for f in fh:
            by_rel.setdefault(f["relationship"], []).append(f)
        for rel, items in sorted(by_rel.items(), key=lambda kv: kv[1][0]["degree"]):
            conds = ", ".join(i["condition"].lower() + (f" (from age {i['onset_age']})" if i["onset_age"] else "") for i in items)
            add(f"Family history: your {rel} had {conds}. Ask whether any checks are recommended for you.",
                "family_history", 2 if items[0]["degree"] == 1 else 3, None)
        for p in preventive_items:
            add(p["text"], "preventive_due", 3, None)

        points.sort(key=lambda p: p["priority"])
        self.t.tool("brief.build_checklist", {"member_id": member.id}, f"{len(points)} points")

        content = {
            "member": {k: snap[k] for k in ("name", "age", "gender", "blood_group", "height_cm", "weight_kg", "measured_on",
                                            "allergies", "conditions", "is_synthetic")},
            "visit": {"date": visit.visit_date.isoformat() if visit else None, "doctor": doctor_name,
                      "specialty": sp.name if sp else None, "hospital": visit.hospital if visit else None},
            "reason": {"text": visit.reason if visit else None, "since": visit.symptoms_since if visit else None},
            "medications": [{"id": m.id, "name": m.name_as_written, "generic": m.generic_name, "strength": m.strength,
                             "instructions": m.dosage_instructions, "start_date": m.start_date.isoformat() if m.start_date else None,
                             "prescribed_by": m.prescribed_by, "source": m.source, "document_id": m.document_id} for m in meds],
            "results": results,
            "previous_visits": prev,
            "open_followups": followups,
            "family_history": fh,
            "changes_since_last_visit": changes,
            "medicine_guidance": [{k: g.get(k) for k in ("medicine", "label", "status", "effect", "message")} for g in med_guidance],
            "preventive": preventive_items,
            "disclaimer": DISCLAIMER,
        }
        facts = {"age": snap["age"], "conditions": [c["name"] for c in snap["conditions"]], "medicines": len(meds),
                 "flagged_results": [r["test_name"] for r in results if r["flag"] in ("low", "high")],
                 "open_followups": len(followups), "visit_with": sp.name if sp else None}

        def mock():
            bits = [f"{snap['name']} ({snap['age']} years) is seeing {('a ' + sp.name) if sp else 'a doctor'}."]
            bits.append(f"Recorded: {len(meds)} current medicine(s), {len(facts['flagged_results'])} result(s) outside the printed range, "
                        f"{len(followups)} open follow-up(s).")
            return {"overview": " ".join(bits)}
        try:
            content["overview"] = str(complete_json("visit_summary", OVERVIEW_SYSTEM, f"Facts: {facts}", self.t, mock=mock)
                                      .get("overview", ""))
        except (LLMError, AttributeError):
            content["overview"] = mock()["overview"]
        return {"content": content, "points": points}

    def save(self, member: FamilyMember, visit: DoctorVisit | None, specialty_id: int | None, built: dict,
             validation: dict, run_id: int) -> VisitBrief:
        version = 1 + (self.db.scalar(select(func.max(VisitBrief.version)).where(
            VisitBrief.member_id == member.id, VisitBrief.visit_id == (visit.id if visit else None))) or 0)
        brief = VisitBrief(family_id=member.family_id, member_id=member.id, visit_id=visit.id if visit else None,
                           specialty_id=specialty_id, version=version, content=built["content"], validation=validation,
                           agent_run_id=run_id)
        self.db.add(brief)
        self.db.flush()
        blocked = set(validation.get("blocked_indexes", []))
        for i, p in enumerate(built["points"]):
            if i in blocked:
                continue
            carried = int(p["source_ref"].split(":")[1]) if (p["source_ref"] or "").startswith("point:") else None
            self.db.add(VisitDiscussionPoint(family_id=member.family_id, brief_id=brief.id, member_id=member.id,
                                             visit_id=visit.id if visit else None, text=p["text"],
                                             origin_rule=p["origin_rule"], priority=p["priority"],
                                             source_ref=p["source_ref"], sort_order=i, carried_from_id=carried))
        self.db.flush()
        self.t.tool("db.save_visit_brief", {"brief_id": brief.id, "version": version}, f"{len(built['points']) - len(blocked)} points saved")
        return brief
