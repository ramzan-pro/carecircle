"""Preventive Care Agent: evidence-based general reminders and safety validation of patient-facing text."""
from __future__ import annotations

import re
from datetime import date

from sqlalchemy.orm import Session

from ..config import get_settings
from ..llm import LLMError, complete_json
from ..reference_data import BANNED_PATTERNS, EPI_MILESTONES_WEEKS, EPI_SOURCE, PREVENTIVE
from .base import RunTracker

REVIEW_SYSTEM = """You are the Preventive Care safety reviewer of a family health app that is NOT a doctor.
Review patient-facing text items. Flag any item that: states or implies a diagnosis; predicts a disease;
recommends a medicine or supplement dose; suggests starting, stopping or changing medication; presents food
as treatment or a cure; makes a claim not supported by evidence; or links weather to a specific illness.
Questions for a doctor and general healthy-eating guidance are fine.
Return JSON: {"issues": [{"index": int, "problem": str}], "clinician_review": bool}"""


class PreventiveCareAgent:
    name = "preventive_care"

    def __init__(self, db: Session, t: RunTracker):
        self.db, self.t = db, t

    def validate(self, items: list[str], context: str) -> dict:
        """Rule check always; LLM review when a model is configured. Blocks unsafe items."""
        issues = []
        for i, text in enumerate(items):
            for pat in BANNED_PATTERNS:
                if re.search(pat, text or "", re.I):
                    issues.append({"index": i, "problem": f"Unsafe wording matched rule /{pat}/", "text": text[:160]})
                    break
        self.t.tool("safety.rule_check", {"context": context, "items": len(items)}, f"{len(issues)} issues")
        clinician = False
        if get_settings().llm_enabled and items:
            try:
                numbered = "\n".join(f"{i}. {x}" for i, x in enumerate(items))
                r = complete_json("preventive_care", REVIEW_SYSTEM, f"Context: {context}\nItems:\n{numbered}", self.t,
                                  mock=lambda: {"issues": [], "clinician_review": False})
                for iss in r.get("issues", []):
                    idx = int(iss.get("index", -1))
                    if 0 <= idx < len(items) and not any(x["index"] == idx for x in issues):
                        issues.append({"index": idx, "problem": iss.get("problem", "flagged"), "text": items[idx][:160]})
                clinician = bool(r.get("clinician_review"))
            except (LLMError, ValueError, TypeError) as e:
                self.t.tool("safety.llm_review", {}, f"skipped: {e}")
        return {"passed": not issues, "issues": issues, "blocked_indexes": sorted({x["index"] for x in issues}),
                "clinician_review": clinician}

    def due_items(self, snapshot: dict, family_history: list[dict]) -> list[dict]:
        """Age-based general preventive information for a member."""
        out = []
        age = snapshot.get("age")
        months = snapshot.get("age_months")
        gender = (snapshot.get("gender") or "").lower()
        if months is not None and months < 18:
            weeks = months * 4.345
            nxt = next(((w, lbl) for w, lbl in EPI_MILESTONES_WEEKS if w >= weeks - 2), None)
            if nxt:
                out.append({"key": f"epi_{nxt[0]}", "text": f"Routine vaccinations are scheduled at {nxt[1]}. Check the vaccination card for doses that are due.",
                            "source": EPI_SOURCE})
        if age is not None:
            for p in PREVENTIVE:
                if p["min_age"] <= age <= p["max_age"] and (p["gender"] is None or p["gender"] == gender):
                    if p["key"] == "bp_check" and age < p.get("min_age_screen", 0):
                        continue
                    text = p["text"]
                    if p["key"] == "diabetes_screen" and any("diabet" in f["condition"].lower() for f in family_history):
                        text = "Family history of diabetes: ask whether blood sugar (diabetes) screening is due."
                    out.append({"key": p["key"], "text": text, "source": p["source"]})
        self.t.tool("preventive.schedule_lookup", {"age": age, "gender": gender}, [x["key"] for x in out])
        return out


def weekday_name(d: date) -> str:
    return d.strftime("%A").lower()
