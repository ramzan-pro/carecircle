"""Offline tests for handwritten-prescription reading logic (no LLM calls)."""
import re

import pytest

from app.agents.base import RunTracker
from app.agents.document import DocumentIntelligenceAgent, _best_brand, _norm_name
from app.db import SessionLocal
from app.main import migrate
from app.reference_data import BANNED_PATTERNS
from app.seed import seed_reference_data


@pytest.fixture(scope="module")
def agent():
    migrate()
    db = SessionLocal()
    seed_reference_data(db)
    yield DocumentIntelligenceAgent(db, RunTracker(db, None, "test", "test", "document_intelligence"))
    db.rollback()
    db.close()


def test_normalise_names():
    assert _norm_name("Tab. Jentin Met (50/500)") == "jentin met"
    assert _norm_name("Cap. Risek 20 mg") == "risek"
    assert _norm_name("Jentin-Met") == "jentin met"


def test_brand_matching(agent):
    brands = agent._brand_index()
    assert _best_brand("Tab. Jentin Met (50/500)", brands)[0] == "jentin met"
    assert _best_brand("Tab. Milgesic", brands)[0] == "wilgesic"  # one-letter misreading still finds the brand
    assert _best_brand("Tab. Xyzabc", brands)[0] is None
    assert agent.map_generic("Tab. Jentin Met (50/500)")[0] == "sitagliptin + metformin"


def test_consensus_majority_and_reference(agent):
    base = [{"name_as_written": "Tab. Milgesic", "other_possible_readings": ["Tab. Wilgesic"],
             "instructions_english": "1 tablet (timing unclear)", "confidence": 0.4}]
    extra = [[{"name_as_written": "Tab. Wilgesic", "instructions_english": "1 tablet at night", "instructions_original": "۱ گولی رات کو",
               "duration": "1 month", "confidence": 0.8}],
             [{"name_as_written": "Tab. Wilgesic", "instructions_english": "1 tablet at night.", "confidence": 0.7}]]
    warnings: list[str] = []
    m = agent._consensus(base, extra, warnings)[0]
    assert m["reference_match"]["brand"] == "Wilgesic"
    assert m["name_check"] == "matched_reference"
    assert m["instruction_agreement"] == "2/3" and m["instruction_readings_agree"]
    assert m["instructions_english"].startswith("1 tablet at night") and m["duration"] == "1 month"
    assert m["name_as_written"] == "Tab. Wilgesic"  # majority reading wins over the first reading
    assert "Tab. Milgesic" in m["name_readings"]  # every reading is kept for the user to see

    # all three readings differ and none is a known brand -> flagged for the user
    warnings2: list[str] = []
    u = agent._consensus([{"name_as_written": "Tab. Qorvax"}],
                         [[{"name_as_written": "Tab. Lumetrin"}], [{"name_as_written": "Tab. Pexadol"}]], warnings2)[0]
    assert u["name_check"] == "uncertain" and u["reference_match"] is None and warnings2


def test_patient_name_partial_match(agent):
    class M:
        full_name = "Muhammad Ahmed Khan"
    r = agent.post_process({"patient_name": "Ahmed", "medications": [], "warnings": ["Patient name may not match"]}, M())
    assert r["patient_name_matches"] and not r["warnings"]
    r = agent.post_process({"patient_name": "Sara Malik", "medications": [], "warnings": []}, M())
    assert not r["patient_name_matches"] and r["warnings"]


@pytest.mark.parametrize("text,blocked", [
    ("Talk to your doctor if you have questions.", False),
    ("Do not stop the medicine without your doctor.", False),
    ("You have diabetes.", True),
    ("Stop taking the medicine.", True),
    ("Take 1000 IU daily.", True),
])
def test_safety_wording(text, blocked):
    assert any(re.search(p, text, re.I) for p in BANNED_PATTERNS) == blocked
