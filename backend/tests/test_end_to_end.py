"""End-to-end test of the hackathon demo flow against the local database (mock LLM unless a key is set).

Run:  .venv\\Scripts\\python.exe -m pytest -q
Re-seeds the synthetic demo family first.
"""
import uuid

import pytest
from fastapi.testclient import TestClient

from app.db import SessionLocal
from app.main import app
from app.seed import DEMO_DOCS_DIR, DEMO_EMAIL, DEMO_PASSWORD, seed_demo, seed_reference_data


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        with SessionLocal() as db:
            seed_reference_data(db)
            seed_demo(db)
        yield c


@pytest.fixture(scope="module")
def auth(client):
    r = client.post("/api/auth/login", json={"email": DEMO_EMAIL, "password": DEMO_PASSWORD})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['token']}"}


def _job(client, auth, r):
    """Long workflows run as background jobs; TestClient finishes them before returning."""
    assert r.status_code == 200, r.text
    j = client.get(f"/api/jobs/{r.json()['job_id']}", headers=auth).json()
    assert j["status"] == "done", j
    return j["result"]


def _members(client, auth):
    return {m["full_name"]: m for m in client.get("/api/members", headers=auth).json()}


def test_family_tree_history(client, auth):
    ms = _members(client, auth)
    assert len(ms) == 4
    d = client.get(f"/api/members/{ms['Ayesha Khan']['id']}", headers=auth).json()
    fh = {(x["relationship"], x["condition"]) for x in d["family_history"]}
    assert ("father", "Heart attack") in fh and ("mother", "Hypothyroidism") in fh
    # spouse is not a blood relative
    assert not any(x["person_name"] == "Ahmed Khan" for x in d["family_history"])
    b = client.get(f"/api/members/{ms['Bilal Khan']['id']}", headers=auth).json()
    rels = {x["relationship"] for x in b["family_history"]}
    assert "paternal grandfather" in rels and "maternal grandfather" in rels and "father" in rels


def test_upload_extract_verify_nutrition(client, auth):
    ms = _members(client, auth)
    fid = ms["Ahmed Khan"]["id"]
    for name in ("ahmed_vitamin_d_lab_report_SYNTHETIC.pdf", "ahmed_prescription_SYNTHETIC.pdf"):
        with open(DEMO_DOCS_DIR / name, "rb") as f:
            r = client.post("/api/documents", headers=auth, data={"member_id": str(fid)},
                            files={"file": (name, f, "application/pdf")})
        assert r.status_code == 200, r.text
        doc = client.get(f"/api/documents/{r.json()['id']}", headers=auth).json()
        assert doc["status"] == "needs_review", doc
        payload = doc["extraction"]["payload"]
        if "lab" in name:
            vd = [x for x in payload["lab_results"] if "vitamin d" in x["test_name"].lower()]
            assert vd and vd[0]["flag"] == "low"
        else:
            gens = {m["generic_name"] for m in payload["medications"]}
            assert {"metformin", "omeprazole"} <= gens
        v = client.post(f"/api/documents/{doc['id']}/verify", headers=auth, json=payload)
        assert v.status_code == 200, v.text
        assert not v.json()["errors"], v.json()
    recs = client.get(f"/api/recommendations?member_id={fid}", headers=auth).json()
    titles = " | ".join(r["title"] for r in recs)
    assert "Vitamin D" in titles or "vitamin d" in titles.lower()
    assert any("Vitamin B12" in r["title"] for r in recs), titles
    g = client.get(f"/api/members/{fid}/medicine-guidance", headers=auth).json()
    assert any(x.get("label") == "Metformin" for x in g)
    # no duplicates; curated "do not stop the medicine" wording is not blocked
    refs = [r["trigger_ref"] for r in recs]
    assert len(refs) == len(set(refs)), refs
    assert sum(1 for r in recs if r["trigger"] == "lab_result") == 2, titles  # vitamin D low + HbA1c high (new report only)
    assert not [r for r in recs if r["status"] == "blocked"], [r["validation"] for r in recs if r["status"] == "blocked"]
    vd = next(r for r in recs if "Vitamin D" in r["title"])
    assert "Mushrooms (UV-exposed)" in str(vd["content"]["foods"]) and "Orange" not in str(vd["content"]["foods"])


def test_medicine_conflict_and_unknown(client, auth):
    ms = _members(client, auth)
    mid = ms["Ayesha Khan"]["id"]
    client.post(f"/api/members/{mid}/medications", headers=auth,
                json={"name_as_written": "Esidrex", "strength": "25 mg", "dosage_instructions": "once daily"})
    client.post(f"/api/members/{mid}/medications", headers=auth, json={"name_as_written": "Norvasc", "strength": "5 mg"})
    g = client.get(f"/api/members/{mid}/medicine-guidance", headers=auth).json()
    diuretic = [x for x in g if x.get("label", "").startswith("Thiazide")]
    assert diuretic and diuretic[0]["status"] == "needs_doctor"  # blocked by losartan (ARB)
    assert any(x["status"] == "no_reference" and x["medicine"] == "Norvasc" for x in g)


def test_visit_brief(client, auth):
    ms = _members(client, auth)
    mid = ms["Ayesha Khan"]["id"]
    upcoming = [v for v in client.get(f"/api/visits?member_id={mid}", headers=auth).json() if v["status"] == "upcoming"][0]
    res = _job(client, auth, client.post("/api/briefs/prepare", headers=auth, json={"member_id": mid, "visit_id": upcoming["id"]}))
    b = client.get(f"/api/briefs/{res['brief_id']}", headers=auth).json()
    rules = {p["origin_rule"] for p in b["points"]}
    assert {"symptoms", "open_follow_up", "family_history", "medicine_problem", "medicine_nutrient"} <= rules, rules
    assert b["content"]["family_history"]
    pdf = client.get(f"/api/briefs/{b['id']}/pdf", headers=auth)
    assert pdf.status_code == 200 and pdf.content[:4] == b"%PDF"
    # post-visit: one point not discussed -> carried into the next brief
    pts = b["points"]
    body = {"diagnosis": "Hypertension", "points": [{"id": p["id"], "discussed": i != 0} for i, p in enumerate(pts)]}
    assert client.post(f"/api/visits/{upcoming['id']}/complete", headers=auth, json=body).status_code == 200
    res2 = _job(client, auth, client.post("/api/briefs/prepare", headers=auth, json={"member_id": mid, "specialty_id": upcoming["specialty_id"]}))
    b2 = client.get(f"/api/briefs/{res2['brief_id']}", headers=auth).json()
    assert any(p["origin_rule"] == "carried_forward" and p["text"] == pts[0]["text"] for p in b2["points"])


def test_weekly_menu(client, auth):
    _job(client, auth, client.post("/api/menus/generate", headers=auth))
    menu = client.get("/api/menus/current", headers=auth).json()
    assert len({i["day_index"] for i in menu["items"]}) == 7
    text = " ".join((i["dish"] + " " + " ".join(i["ingredients"])).lower() for i in menu["items"])
    assert "peanut" not in text  # Bilal: severe peanut allergy
    notes = {a["member"]: " ".join(a["notes"]) for a in menu["content"]["adjustments"]}
    # Zara is just over 12 months (toddler rules); Bilal is 5
    assert "whole nuts" in notes["Zara Khan"].lower() and "peanuts allergy" in notes["Bilal Khan"].lower()
    assert "Ahmed Khan" in notes and "rice/roti" in notes["Ahmed Khan"]  # type 2 diabetes
    assert menu["content"]["grocery_list"]
    assert client.get(f"/api/menus/{menu['id']}/pdf", headers=auth).content[:4] == b"%PDF"


def test_daily_workflow_and_agent_log(client, auth):
    _job(client, auth, client.post("/api/workflows/daily/run", headers=auth))
    runs = client.get("/api/agent-runs", headers=auth).json()
    workflows = {g["workflow"] for g in runs}
    assert {"document_extraction", "document_verification", "visit_brief", "weekly_menu", "daily"} <= workflows
    detail = client.get(f"/api/agent-runs?workflow_run={runs[0]['workflow_run']}", headers=auth).json()
    assert detail and all(d["tool_trace"] is not None for d in detail)
    notes = client.get("/api/notifications", headers=auth).json()
    cats = {n["category"] for n in notes}
    assert {"visit_brief", "weekly_menu", "medication"} <= cats, cats


def test_family_isolation(client, auth):
    email = f"other-{uuid.uuid4().hex[:8]}@family-health.test"
    r = client.post("/api/auth/register", json={"family_name": "Other", "full_name": "Other Owner", "email": email,
                                                "password": "TestPass123!"})
    other = {"Authorization": f"Bearer {r.json()['token']}"}
    ms = _members(client, auth)
    assert client.get(f"/api/members/{ms['Ahmed Khan']['id']}", headers=other).status_code == 404
    assert client.get("/api/members", headers=other).json() == []
    docs = client.get("/api/documents", headers=auth).json()
    assert client.get(f"/api/documents/{docs[0]['id']}", headers=other).status_code == 404
    assert client.get("/api/members", headers={}).status_code == 401
