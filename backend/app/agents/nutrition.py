"""Nutrition Agent (PRD §5): food suggestions, medicine-based nutrient guidance, weekly family menu.

Food and nutrient facts come from the structured tables (food_nutrients, medication_nutrient_interactions),
never from the model. The model only writes explanations / meal ideas, which are safety-checked.
"""
from __future__ import annotations

import copy
from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..llm import LLMError, complete_json
from ..models import FoodNutrient, LabResult, Medication, MedicationNutrientInteraction
from ..reference_data import FOOD_GROUP_LABELS, LAB_NUTRIENT_RULES, NUTRIENT_LABELS
from .base import RunTracker

DIET_RANK = {"vegetarian": 0, "eggetarian": 1, "non_vegetarian": 2}

ALLERGEN_SYNONYMS = {
    "nut": ["tree nuts", "peanut"], "nuts": ["tree nuts", "peanut"], "tree nut": ["tree nuts"], "tree nuts": ["tree nuts"],
    "peanut": ["peanut"], "peanuts": ["peanut"], "groundnut": ["peanut"],
    "milk": ["milk"], "dairy": ["milk"], "lactose": ["milk"], "cow's milk": ["milk"],
    "egg": ["egg"], "eggs": ["egg"], "fish": ["fish"], "seafood": ["fish", "shellfish"], "shellfish": ["shellfish"],
    "wheat": ["gluten"], "gluten": ["gluten"], "soy": ["soy"], "soya": ["soy"], "sesame": ["sesame"],
    "citrus": ["citrus"], "seeds": ["seeds"],
}
INGREDIENT_ALLERGENS = {
    "milk": ["milk", "yogurt", "yoghurt", "dahi", "raita", "paneer", "cheese", "kheer", "lassi", "custard"],
    "egg": ["egg", "omelette", "omelet"],
    "fish": ["fish", "salmon", "sardine", "mackerel", "rohu"],
    "shellfish": ["prawn", "shrimp", "crab"],
    "tree nuts": ["almond", "walnut", "cashew", "pistachio"],
    "peanut": ["peanut"],
    "gluten": ["atta", "roti", "wheat", "oats", "toast", "sandwich", "paratha", "cereal", "bread", "naan"],
    "soy": ["tofu", "soy"],
    "sesame": ["sesame", "til"],
    "citrus": ["orange", "grapefruit", "lemon", "kinnow"],
    "seeds": ["pumpkin seed", "sunflower seed", "flaxseed", "chia"],
}
NON_VEG_WORDS = ["chicken", "mutton", "beef", "fish", "qeema", "keema", "liver", "salmon", "sardine", "rohu", "prawn"]
EGG_WORDS = ["egg", "omelette"]

EXPLAIN_SYSTEM = """You are the Nutrition Agent of a family health app (not a doctor).
Write short, practical, culturally appropriate food guidance using ONLY the foods provided.
Never mention supplement doses, never suggest changing medicines, never call food a treatment or cure,
never diagnose. Keep sentences simple. Return JSON:
{"summary": str, "meal_ideas": [str, str, str]}"""

MENU_SYSTEM = """You are the Nutrition Agent of a family health app. Plan ONE 7-day home-cooked menu the whole
household can eat together (all ages). Use the cuisine given. Respect EVERY excluded food and the diet type.
Include fruits, vegetables, nuts/seeds (when allowed), protein and whole grains/legumes across the week.
Keep leafy greens in similar amounts each week. No supplements, no medical claims.
Be compact: dish names under 10 words, at most 6 short main ingredients per dish (no spices, oil or salt),
at most 5 notes of one sentence each. Do not use double quotes inside any text value.
Return JSON: {"days": [{"day": "Monday", "meals": {"breakfast": {"dish": str, "ingredients": [str]},
 "lunch": {...}, "dinner": {...}, "snack": {...}}}], "notes": [str]} with exactly 7 days."""

# ---------------------------------------------------------------- offline menu template
# (dish, ingredients, vegetarian alternative (dish, ingredients) or None)
_T = [
    {"breakfast": ("Vegetable omelette with whole-wheat roti", ["eggs", "tomatoes", "onion", "whole wheat atta"],
                   ("Besan chilla with tomatoes", ["gram flour (besan)", "tomatoes", "onion"])),
     "lunch": ("Daal with brown rice and cucumber raita", ["lentils (daal)", "brown rice", "yogurt", "cucumber"], None),
     "dinner": ("Chicken and spinach (palak) curry with roti", ["chicken", "spinach (palak)", "whole wheat atta"],
                ("Palak paneer with roti", ["paneer", "spinach (palak)", "whole wheat atta"])),
     "snack": ("Guava and a few almonds", ["guava", "almonds"], None)},
    {"breakfast": ("Oats porridge with milk and banana", ["oats", "milk", "banana"], None),
     "lunch": ("Chana (chickpea) curry with roti", ["chickpeas (chana)", "tomatoes", "whole wheat atta"], None),
     "dinner": ("Baked fish with potatoes and carrots", ["rohu fish", "potatoes", "carrots"],
                ("Mixed vegetable curry with daal", ["potatoes", "carrots", "lentils (daal)"])),
     "snack": ("Yogurt with chopped dates", ["yogurt", "dates"], None)},
    {"breakfast": ("Boiled eggs, whole-wheat toast and an orange", ["eggs", "whole wheat bread", "orange"],
                   ("Paneer sandwich and an orange", ["paneer", "whole wheat bread", "orange"])),
     "lunch": ("Rajma (kidney beans) with brown rice", ["kidney beans (rajma)", "brown rice", "tomatoes"], None),
     "dinner": ("Lean qeema with peas and roti", ["lean mutton mince", "peas", "whole wheat atta"],
                ("Mixed daal with peas and roti", ["lentils (daal)", "peas", "whole wheat atta"])),
     "snack": ("Papaya", ["papaya"], None)},
    {"breakfast": ("Aloo paratha (light oil) with yogurt", ["whole wheat atta", "potatoes", "yogurt"], None),
     "lunch": ("Bhindi (okra) with daal and roti", ["okra (bhindi)", "lentils (daal)", "whole wheat atta"], None),
     "dinner": ("Chicken pulao with raita and salad", ["chicken", "brown rice", "yogurt", "tomatoes", "cucumber"],
                ("Vegetable pulao with raita and salad", ["brown rice", "peas", "carrots", "yogurt", "tomatoes"])),
     "snack": ("Apple and walnuts", ["apple", "walnuts"], None)},
    {"breakfast": ("Fortified cereal with milk and banana", ["fortified breakfast cereal", "milk", "banana"], None),
     "lunch": ("Sarson ka saag with roti", ["mustard greens (sarson)", "spinach (palak)", "whole wheat atta"], None),
     "dinner": ("Fish curry with brown rice", ["rohu fish", "tomatoes", "brown rice"],
                ("Tofu and vegetable curry with brown rice", ["calcium-set tofu", "tomatoes", "brown rice", "bell peppers"])),
     "snack": ("Seasonal fruit (mango or guava)", ["mango"], None)},
    {"breakfast": ("Egg and vegetable sandwich", ["eggs", "whole wheat bread", "tomatoes", "cucumber"],
                   ("Besan chilla with vegetables", ["gram flour (besan)", "tomatoes", "bell peppers"])),
     "lunch": ("Chickpea and vegetable salad with roti", ["chickpeas (chana)", "tomatoes", "cucumber", "whole wheat atta"], None),
     "dinner": ("Chicken karahi with broccoli and bell peppers", ["chicken", "broccoli", "bell peppers", "tomatoes", "whole wheat atta"],
                ("Paneer karahi with broccoli and bell peppers", ["paneer", "broccoli", "bell peppers", "tomatoes", "whole wheat atta"])),
     "snack": ("Roasted chana and pumpkin seeds", ["roasted chickpeas (chana)", "pumpkin seeds"], None)},
    {"breakfast": ("Oats with milk, chia seeds and strawberries", ["oats", "milk", "chia seeds", "strawberries"], None),
     "lunch": ("Daal chawal with salad", ["lentils (daal)", "brown rice", "cucumber", "tomatoes"], None),
     "dinner": ("Grilled chicken with mashed potatoes and sautéed spinach", ["chicken", "potatoes", "spinach (palak)"],
                ("Lentil kebabs with mashed potatoes and sautéed spinach", ["lentils (daal)", "potatoes", "spinach (palak)"])),
     "snack": ("Kiwi and yogurt", ["kiwi", "yogurt"], None)},
]
_SAFE_POOL = [
    ("Daal with brown rice and salad", ["lentils (daal)", "brown rice", "cucumber", "tomatoes"]),
    ("Mixed vegetable curry with brown rice", ["potatoes", "carrots", "peas", "brown rice"]),
    ("Banana", ["banana"]), ("Guava", ["guava"]), ("Papaya", ["papaya"]),
    ("Rice and lentil khichdi with vegetables", ["brown rice", "lentils (daal)", "carrots", "peas"]),
]
DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]


def _norm_allergens(allergen: str) -> list[str]:
    a = allergen.strip().lower()
    if a in ALLERGEN_SYNONYMS:
        return ALLERGEN_SYNONYMS[a]
    for k, v in ALLERGEN_SYNONYMS.items():
        if k in a:
            return v
    return [a]


def _text_hits(text: str, allergen_keys: set[str], extra_words: set[str]) -> list[str]:
    t = text.lower()
    hits = []
    for key in allergen_keys:
        words = INGREDIENT_ALLERGENS.get(key, [key])
        if any(w in t for w in words):
            hits.append(key)
    hits += [w for w in extra_words if w and w in t]
    return hits


class NutritionAgent:
    name = "nutrition"

    def __init__(self, db: Session, t: RunTracker):
        self.db, self.t = db, t
        self._foods: list[FoodNutrient] | None = None

    # ------------------------------------------------------------------ food lookup tool
    def foods(self) -> list[FoodNutrient]:
        if self._foods is None:
            self._foods = list(self.db.scalars(select(FoodNutrient)))
        return self._foods

    def foods_for(self, nutrients: list[str], snap: dict, avoid: list[str] | None = None, per_group: int = 4) -> dict:
        """Foods rich in the given nutrients, filtered by diet, allergies, restrictions and age."""
        allergen_keys = {k for a in snap.get("allergies", []) for k in _norm_allergens(a["allergen"])}
        allergen_names = {a["allergen"].lower() for a in snap.get("allergies", [])}
        diet = snap.get("diet_type", "non_vegetarian")
        restrictions = [r.lower().replace("no ", "").strip() for r in snap.get("restrictions", [])]
        avoid_l = [a.lower() for a in (avoid or [])]
        months = snap.get("age_months")
        grouped: dict[str, list[dict]] = {g: [] for g in FOOD_GROUP_LABELS}
        for f in self.foods():
            score = len(set(f.nutrients) & set(nutrients))
            if score == 0:
                continue
            if DIET_RANK[f.diet] > DIET_RANK.get(diet, 2):
                continue
            fname = f.food.lower()
            if set(f.allergens) & allergen_keys or any(a in fname for a in allergen_names):
                continue
            if any(r and r in fname for r in restrictions) or any(a.split()[0] in fname for a in avoid_l if a):
                continue
            if months is not None and months < f.min_age_months:
                continue
            note = f.child_safety_note if (months is not None and months < 60) else None
            grouped[f.food_group].append({"food": f.food, "nutrients": [NUTRIENT_LABELS[n] for n in f.nutrients if n in nutrients],
                                          "score": score, "note": note})
        for g in grouped:
            grouped[g] = sorted(grouped[g], key=lambda x: -x["score"])[:per_group]
        self.t.tool("nutrient_db.foods_for", {"nutrients": nutrients, "diet": diet, "allergies": sorted(allergen_keys)},
                    {g: len(v) for g, v in grouped.items()})
        return {g: v for g, v in grouped.items() if v}

    # ------------------------------------------------------------------ medicine–nutrient guidance (§5.3)
    def medicine_guidance(self, snap: dict, meds: list[Medication]) -> list[dict]:
        rules = list(self.db.scalars(select(MedicationNutrientInteraction)))
        all_generics = {c for m in meds for c in _components(m.generic_name or m.name_as_written)}
        cond_text = " ".join(c["name"].lower() for c in snap.get("conditions", []))
        out = []
        for med in meds:
            parts = _components(med.generic_name)  # "sitagliptin + metformin" -> both ingredients
            gen = (med.generic_name or "").lower().strip()
            matched = [r for r in rules if any(p in r.match_terms for p in parts)]
            if not matched:
                out.append({"medication_id": med.id, "medicine": med.name_as_written, "generic": med.generic_name,
                            "status": "no_reference",
                            "message": "This medicine is not in our reviewed medicine–nutrient list, so no food guidance is given."
                                       + ("" if med.generic_name else " Confirm the generic name to check again.")})
                self.t.tool("med_nutrient_reference.lookup", {"medicine": med.name_as_written, "generic": med.generic_name}, "no entry")
                continue
            for r in matched:
                self.t.tool("med_nutrient_reference.lookup", {"medicine": med.name_as_written, "generic": gen}, r.label)
                item = {"medication_id": med.id, "medicine": med.name_as_written, "generic": med.generic_name,
                        "interaction_id": r.id, "label": r.label, "kind": r.kind,
                        "nutrients": [NUTRIENT_LABELS.get(n, n) for n in r.nutrients], "effect": r.effect,
                        "guidance": r.guidance, "foods_avoid": r.foods_avoid, "clinician_review": r.clinician_review,
                        "visit_question": r.visit_question, "source": r.source_citation, "foods": {}}
                blockers = [c for c in r.blocked_by_conditions if c in cond_text]
                blockers += [g for g in r.blocked_by_medicines if g in all_generics and g not in parts]
                if blockers:
                    item.update(status="needs_doctor",
                                message=f"Because of {', '.join(blockers)}, we do not suggest food changes for this. Please ask your doctor.",
                                clinician_review=True)
                    self.t.tool("safety.conflict_check", {"rule": r.label}, f"blocked by {blockers}")
                elif r.kind in ("depletes", "keep_steady") and r.nutrients:
                    item["status"] = "guidance"
                    item["foods"] = self.foods_for(r.nutrients, snap, avoid=r.foods_avoid, per_group=3)
                else:
                    item["status"] = "guidance"
                out.append(item)
        return out

    def explain(self, snap: dict, reason: str, foods: dict) -> dict:
        food_list = {FOOD_GROUP_LABELS[g]: [f["food"] for f in v] for g, v in foods.items()}

        def mock():
            meal = [f["food"].lower() for g in ("animal", "vegetables", "grains_legumes") for f in foods.get(g, [])]
            snack = [f["food"].lower() for g in ("fruits", "nuts_seeds") for f in foods.get(g, [])]
            ideas = []
            if len(meal) >= 2:
                ideas.append(f"Include {meal[0]} or {meal[1]} in lunch or dinner a few times this week.")
            elif meal:
                ideas.append(f"Include {meal[0]} in a regular meal this week.")
            if snack:
                ideas.append(f"For snacks, try {' or '.join(snack[:2])}.")
            ideas.append("Spread these foods across the week rather than eating a lot at once.")
            return {"summary": f"The foods below are good sources and fit {snap['name']}'s diet, allergies and age.",
                    "meal_ideas": ideas}
        try:
            r = complete_json("nutrition", EXPLAIN_SYSTEM,
                              f"Person: {snap['name']}, age {snap.get('age')}, diet {snap.get('diet_type')}.\n"
                              f"Reason: {reason}\nAllowed foods by group: {food_list}", self.t, mock=mock)
            if not isinstance(r, dict) or "summary" not in r:
                return mock()
            return {"summary": str(r.get("summary", "")), "meal_ideas": [str(x) for x in r.get("meal_ideas", [])][:4]}
        except LLMError:
            return mock()

    def lab_recommendations(self, snap: dict, lab_ids: list[int] | None = None) -> list[dict]:
        q = select(LabResult).where(LabResult.member_id == snap["member_id"], LabResult.verified.is_(True),
                                    LabResult.flag.in_(["low", "high"]))
        if lab_ids is not None:
            if not lab_ids:
                return []
            q = q.where(LabResult.id.in_(lab_ids))
        out = []
        for lab in self.db.scalars(q):
            name = f" {lab.test_name.lower()} "
            for keys, direction, nutrients, clinician in LAB_NUTRIENT_RULES:
                if lab.flag == direction and any(k in name for k in keys):
                    if not lab.unit or not lab.ref_text:
                        self.t.tool("safety.lab_context_check", {"lab": lab.test_name}, "missing unit/range — skipped")
                        break
                    foods = self.foods_for(nutrients, snap)
                    reason = (f"The {lab.test_name} result ({lab.value_text} {lab.unit or ''}) is {lab.flag} compared with "
                              f"the printed reference range ({lab.ref_text}).")
                    out.append({"lab_result_id": lab.id, "test": lab.test_name, "flag": lab.flag,
                                "nutrients": [NUTRIENT_LABELS[n] for n in nutrients], "reason": reason, "foods": foods,
                                "clinician_review": clinician, "source": "Nutrient values: USDA FoodData Central; NIH ODS fact sheets"})
                    break
        self.t.tool("nutrition.lab_rules", {"member_id": snap["member_id"]}, f"{len(out)} recommendations")
        return out

    # ------------------------------------------------------------------ weekly family menu (§5.4)
    def weekly_menu(self, household: list[dict], med_guidance: dict[int, list[dict]], cuisine: str, budget: str | None) -> dict:
        severe_keys: set[str] = set()
        mild: list[tuple[str, str, list[str]]] = []
        severe_people: list[tuple[str, str]] = []
        for s in household:
            for a in s["allergies"]:
                if a["category"] != "food":
                    continue
                keys = _norm_allergens(a["allergen"])
                if a["severity"] == "severe":
                    severe_keys.update(keys)
                    severe_people.append((s["name"], a["allergen"]))
                else:
                    mild.append((s["name"], a["allergen"], keys))
        avoid_words: set[str] = set()
        for items in med_guidance.values():
            for g in items:
                for fa in g.get("foods_avoid") or []:
                    if "grapefruit" in fa.lower():
                        avoid_words.add("grapefruit")
        strictest = min((s.get("diet_type", "non_vegetarian") for s in household), key=lambda d: DIET_RANK.get(d, 2),
                        default="non_vegetarian")
        restrictions = sorted({r.lower() for s in household for r in s.get("restrictions", [])})
        self.t.tool("menu.constraints", {"members": len(household)},
                    {"exclude_allergens": sorted(severe_keys), "diet": strictest, "avoid": sorted(avoid_words),
                     "restrictions": restrictions})

        def mock():
            days = []
            for i, d in enumerate(_T):
                meals = {}
                for meal, (dish, ing, alt) in d.items():
                    if alt and strictest != "non_vegetarian":
                        is_nonveg = any(w in (dish + " ".join(ing)).lower() for w in NON_VEG_WORDS)
                        is_egg = any(w in (dish + " ".join(ing)).lower() for w in EGG_WORDS)
                        if is_nonveg or (is_egg and strictest == "vegetarian"):
                            dish, ing = alt
                    meals[meal] = {"dish": dish, "ingredients": list(ing)}
                days.append({"day": DAYS[i], "meals": meals})
            return {"days": days, "notes": []}

        constraints = {"cuisine": cuisine, "budget": budget, "diet_type_for_shared_menu": strictest,
                       "exclude_allergens": sorted(severe_keys), "exclude_foods": sorted(avoid_words),
                       "restrictions": restrictions,
                       "ages": [f"{s['name']}: {s.get('age')} ({s['age_group']})" for s in household]}
        try:
            plan = complete_json("nutrition", MENU_SYSTEM, f"Household constraints: {constraints}", self.t, mock=mock,
                                 max_tokens=8000)
            if not isinstance(plan, dict) or len(plan.get("days", [])) != 7:
                self.t.tool("menu.schema_check", {}, "invalid model output — using template")
                plan = mock()
        except LLMError:
            plan = mock()

        plan, replaced = self._enforce(plan, severe_keys, avoid_words, strictest, restrictions)
        adjustments = self._adjustments(household, med_guidance, mild, plan, severe_people)
        plan["adjustments"] = adjustments
        plan["replaced"] = replaced
        plan["constraints"] = constraints
        plan["daily_coverage"] = [self._coverage(d) for d in plan["days"]]
        plan["grocery_list"] = self._grocery(plan)
        return plan

    def _enforce(self, plan: dict, severe: set[str], avoid: set[str], diet: str, restrictions: list[str]):
        replaced = []
        extra = set(avoid) | {r.replace("no ", "").strip() for r in restrictions if r.startswith("no ")}
        if diet != "non_vegetarian":
            extra |= set(NON_VEG_WORDS)
        if diet == "vegetarian":
            extra |= set(EGG_WORDS)
        for day in plan["days"]:
            for meal, m in day["meals"].items():
                text = m.get("dish", "") + " " + " ".join(m.get("ingredients", []))
                hits = _text_hits(text, severe, extra)
                if not hits:
                    continue
                for dish, ing in _SAFE_POOL:
                    if (meal == "snack") != (len(ing) == 1):
                        continue
                    if not _text_hits(dish + " " + " ".join(ing), severe, extra):
                        replaced.append({"day": day["day"], "meal": meal, "removed": m.get("dish"), "because": hits,
                                         "replacement": dish})
                        day["meals"][meal] = {"dish": dish, "ingredients": list(ing)}
                        break
                else:
                    replaced.append({"day": day["day"], "meal": meal, "removed": m.get("dish"), "because": hits,
                                     "replacement": None})
                    day["meals"][meal] = {"dish": "Choose a safe alternative", "ingredients": []}
        self.t.tool("menu.allergen_validator", {}, f"{len(replaced)} dishes replaced")
        return plan, replaced

    def _adjustments(self, household, med_guidance, mild, plan, severe_people=()) -> list[dict]:
        all_text = " ".join((m.get("dish", "") + " " + " ".join(m.get("ingredients", []))).lower()
                            for d in plan["days"] for m in d["meals"].values())
        out = []
        for s in household:
            notes = []
            g, months = s["age_group"], s.get("age_months")
            if g == "infant":
                notes += ["Serve soft, mashed or finely chopped portions.", "No added salt or sugar.",
                          "No honey under 12 months."]
                if months is not None and months < 12:
                    notes.append("Cow's milk only in cooking (not as a main drink) under 12 months.")
            if g in ("infant", "toddler"):
                notes += ["No whole nuts or seeds: grind them or use smooth nut butter.",
                          "Cut grapes and similar round foods into quarters.", "Remove all fish bones; cook eggs fully."]
            if g == "older_adult":
                notes += ["Softer textures if chewing is hard.", "Use less salt."]
            cond = " ".join(c["name"].lower() for c in s.get("conditions", []))
            if "diabet" in cond:
                notes.append("Smaller portion of rice/roti; more vegetables and daal on the plate.")
            if "hypertension" in cond or "blood pressure" in cond:
                notes.append("Use less salt and fewer pickles/papad.")
            if "kidney" in cond or "renal" in cond:
                notes.append("Kidney condition: ask the doctor or dietitian before changing potassium or protein intake.")
            for item in med_guidance.get(s["member_id"], []):
                if item.get("status") != "guidance":
                    continue
                if item["kind"] == "keep_steady":
                    notes.append(f"{item['label']}: keep leafy-green portions similar every week (this menu repeats them on fixed days).")
                if item["kind"] == "raises":
                    notes.append(f"{item['label']}: do not use potassium salt substitutes.")
                if item["kind"] == "timing":
                    notes.append(f"{item['label']}: {item['guidance']}")
            for name, allergen in severe_people:
                if name == s["name"]:
                    notes.append(f"Severe {allergen.lower()} allergy: left out of the whole family menu. Check labels of packaged foods.")
            for name, allergen, keys in mild:
                if name == s["name"] and _text_hits(all_text, set(keys), set()):
                    notes.append(f"Allergy to {allergen}: serve this member a portion without it.")
            if s.get("diet_type") != "non_vegetarian" and s.get("diet_type") is not None:
                notes.append(f"Diet: {s['diet_type'].replace('_', '-')}.")
            if notes:
                out.append({"member_id": s["member_id"], "member": s["name"], "age_group": g, "notes": notes})
        self.t.tool("menu.member_adjustments", {}, f"{len(out)} members with notes")
        return out

    def _match_food(self, ingredient: str) -> FoodNutrient | None:
        i = ingredient.lower()
        for f in self.foods():
            base = f.food.lower().split(" (")[0].split(" /")[0]
            alt = f.food.lower().split("(")[1].rstrip(")") if "(" in f.food else None
            if base in i or i in base or (alt and alt in i) or base.rstrip("s") in i:
                return f
        return None

    def _coverage(self, day: dict) -> dict:
        nutrients, groups = set(), set()
        for m in day["meals"].values():
            for ing in m.get("ingredients", []):
                f = self._match_food(ing)
                if f:
                    nutrients.update(f.nutrients)
                    groups.add(f.food_group)
        return {"day": day["day"], "nutrients": [NUTRIENT_LABELS[n] for n in NUTRIENT_LABELS if n in nutrients],
                "food_groups": [FOOD_GROUP_LABELS[g] for g in FOOD_GROUP_LABELS if g in groups]}

    def _grocery(self, plan: dict) -> list[dict]:
        counts: dict[str, int] = {}
        for d in plan["days"]:
            for m in d["meals"].values():
                for ing in m.get("ingredients", []):
                    counts[ing.lower()] = counts.get(ing.lower(), 0) + 1
        out = []
        for item, n in sorted(counts.items()):
            f = self._match_food(item)
            out.append({"item": item, "times_used": n, "group": FOOD_GROUP_LABELS[f.food_group] if f else "Other"})
        out.sort(key=lambda x: (x["group"], x["item"]))
        return out


def _components(generic: str | None) -> list[str]:
    """Split a combination generic name into its ingredients."""
    import re
    return [p.strip() for p in re.split(r"\+|/|,|\band\b", (generic or "").lower()) if p.strip()]


def week_start_for(d: date) -> date:
    return d - timedelta(days=d.weekday())


def clone(x):
    return copy.deepcopy(x)
