"""Food suggestions and the weekly family menu (PRD §5)."""
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from fastapi.responses import Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import jobs
from ..db import get_db
from ..models import Family, FoodNutrient, MealPlan, MealPlanItem, MedicationNutrientInteraction, NutritionRecommendation, User
from ..pdf import menu_pdf
from ..reference_data import FOOD_GROUP_LABELS, NUTRIENT_LABELS
from ..ratelimit import ai_limit
from ..security import audit, current_user, owned
from ..workflows import run_weekly_menu
from .common import to_dict

router = APIRouter(prefix="/api", tags=["nutrition"])


@router.get("/recommendations")
def recommendations(member_id: int | None = None, user: User = Depends(current_user), db: Session = Depends(get_db)):
    q = select(NutritionRecommendation).where(NutritionRecommendation.family_id == user.family_id,
                                              NutritionRecommendation.status != "dismissed")
    if member_id:
        q = q.where(NutritionRecommendation.member_id == member_id)
    return [to_dict(r) for r in db.scalars(q.order_by(NutritionRecommendation.created_at.desc()))]


@router.post("/recommendations/{rid}/dismiss")
def dismiss(rid: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    r = owned(db.get(NutritionRecommendation, rid), user, "Recommendation")
    r.status = "dismissed"
    db.commit()
    return {"ok": True}


def _plan_out(db: Session, mp: MealPlan) -> dict:
    items = [to_dict(i) for i in db.scalars(select(MealPlanItem).where(MealPlanItem.meal_plan_id == mp.id)
                                            .order_by(MealPlanItem.day_index, MealPlanItem.id))]
    return {**to_dict(mp), "items": items}


@router.get("/menus/current")
def current_menu(user: User = Depends(current_user), db: Session = Depends(get_db)):
    mp = db.scalar(select(MealPlan).where(MealPlan.family_id == user.family_id, MealPlan.status == "active")
                   .order_by(MealPlan.created_at.desc()))
    return _plan_out(db, mp) if mp else None


@router.post("/menus/generate")
def generate_menu(background: BackgroundTasks, user: User = Depends(ai_limit)):
    """Starts the weekly menu in the background; poll GET /api/jobs/{job_id}."""
    fid = user.family_id
    return jobs.start(background, fid, "weekly_menu", lambda s: run_weekly_menu(s, s.get(Family, fid), trigger="user"),
                      ok=lambda r: None if r.get("meal_plan_id") else "The menu could not be made. Please try again.")


@router.patch("/menu-items/{iid}")
def update_item(iid: int, body: dict, user: User = Depends(current_user), db: Session = Depends(get_db)):
    it = db.get(MealPlanItem, iid)
    if it is None:
        raise HTTPException(404, "Not found")
    owned(db.get(MealPlan, it.meal_plan_id), user, "Menu")
    if "cooked" in body:
        it.cooked = bool(body["cooked"])
    if "dish" in body and body["dish"].strip():
        it.dish = body["dish"].strip()[:200]
        it.ingredients = body.get("ingredients", [])
    db.commit()
    return to_dict(it)


@router.get("/menus/{mid}/pdf")
def menu_as_pdf(mid: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    mp = owned(db.get(MealPlan, mid), user, "Menu")
    out = _plan_out(db, mp)
    fam = db.get(Family, user.family_id)
    data = menu_pdf(mp.content, out["items"], fam.name, mp.week_start.isoformat())
    audit(db, user, "export", "meal_plan", mp.id, {"format": "pdf"})
    db.commit()
    return Response(data, media_type="application/pdf", headers={"Content-Disposition": f'attachment; filename="menu-{mp.week_start}.pdf"'})


@router.get("/reference/foods")
def foods(db: Session = Depends(get_db)):
    """Nutrient reference table grouped by food group (PRD §5.1)."""
    table: dict[str, dict[str, list[str]]] = {n: {g: [] for g in FOOD_GROUP_LABELS} for n in NUTRIENT_LABELS}
    for f in db.scalars(select(FoodNutrient)):
        for n in f.nutrients:
            table[n][f.food_group].append(f.food)
    return {"nutrients": NUTRIENT_LABELS, "groups": FOOD_GROUP_LABELS, "table": table}


@router.get("/reference/medicines")
def medicines(db: Session = Depends(get_db)):
    return [to_dict(x) for x in db.scalars(select(MedicationNutrientInteraction).order_by(MedicationNutrientInteraction.id))]
