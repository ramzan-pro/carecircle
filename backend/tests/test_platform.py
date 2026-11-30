"""Public-site readiness: one-click demo, sample documents, rate limits, background jobs, secret hygiene."""
import pytest
from fastapi.testclient import TestClient

from app import ratelimit
from app.agents.base import RunTracker
from app.config import get_settings
from app.db import SessionLocal
from app.llm import LLMError, complete_json
from app.main import app


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture(autouse=True)
def fresh_limits():
    ratelimit.reset()
    yield
    ratelimit.reset()


def _demo(client):
    r = client.post("/api/auth/demo")
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['token']}"}, r.json()


def test_demo_gives_each_visitor_a_private_family(client):
    a, sa = _demo(client)
    b, sb = _demo(client)
    assert sa["family"]["id"] != sb["family"]["id"] and sa["family"]["is_synthetic"]
    ma = client.get("/api/members", headers=a).json()
    assert {m["full_name"] for m in ma} == {"Ahmed Khan", "Ayesha Khan", "Bilal Khan", "Zara Khan"}
    # visitor B cannot see visitor A's members
    assert client.get(f"/api/members/{ma[0]['id']}", headers=b).status_code == 404


def test_sample_document_upload_and_extraction(client):
    h, _ = _demo(client)
    samples = client.get("/api/documents/samples", headers=h).json()
    assert len(samples) == 3
    ahmed = next(m for m in client.get("/api/members", headers=h).json() if m["full_name"] == "Ahmed Khan")
    r = client.post("/api/documents/sample", headers=h, json={"name": samples[0]["name"], "member_id": ahmed["id"]})
    assert r.status_code == 200, r.text
    doc = client.get(f"/api/documents/{r.json()['id']}", headers=h).json()
    assert doc["status"] == "needs_review" and doc["is_synthetic"]
    assert client.post("/api/documents/sample", headers=h, json={"name": "../../.env", "member_id": ahmed["id"]}).status_code == 400


def test_jobs_are_private_to_the_family(client):
    a, _ = _demo(client)
    b, _ = _demo(client)
    job = client.post("/api/menus/generate", headers=a).json()["job_id"]
    assert client.get(f"/api/jobs/{job}", headers=a).json()["status"] == "done"
    assert client.get(f"/api/jobs/{job}", headers=b).status_code == 404


def test_rate_limits(client):
    s = get_settings()
    old_auth, old_ai = s.rate_limit_auth_per_minute, s.rate_limit_ai_per_hour
    try:
        s.rate_limit_auth_per_minute = 3
        codes = [client.post("/api/auth/login", json={"email": "nobody@example.com", "password": "wrong-pass"}).status_code
                 for _ in range(4)]
        assert codes[:3] == [401, 401, 401] and codes[3] == 429
        ratelimit.reset()
        s.rate_limit_auth_per_minute = old_auth
        h, _ = _demo(client)
        s.rate_limit_ai_per_hour = 1
        assert client.post("/api/workflows/daily/run", headers=h).status_code == 200
        r = client.post("/api/workflows/daily/run", headers=h)
        assert r.status_code == 429 and "Retry-After" in r.headers
    finally:
        s.rate_limit_auth_per_minute, s.rate_limit_ai_per_hour = old_auth, old_ai


def test_gateway_address_never_sent_to_browser(client):
    h, _ = _demo(client)
    cfg = client.get("/api/system/config", headers=h).json()
    assert "ai_base_url" not in cfg and "gateway_configured" in str(client.get("/api/system/llm", headers=h).json())
    url = get_settings().ai_base_url
    if url:
        assert url not in str(cfg)


def test_ai_call_budget_per_step():
    s = get_settings()
    old = (s.ai_provider, s.agent_max_iterations)
    db = SessionLocal()
    try:
        s.agent_max_iterations = 0
        if not s.llm_enabled:  # budget is only checked on real calls; simulate by forcing the provider on
            pytest.skip("no AI key configured; budget check runs with a real gateway")
        t = RunTracker(db, None, "test", "test", "test")
        with pytest.raises(LLMError):
            complete_json("nutrition", "x", "y", t, mock=lambda: {})
    finally:
        s.ai_provider, s.agent_max_iterations = old
        db.close()


def test_cron_requires_secret(client):
    s = get_settings()
    old = s.cron_secret
    s.cron_secret = "test-cron-secret-123"
    try:
        assert client.get("/api/cron/daily").status_code == 403
        assert client.get("/api/cron/daily", headers={"Authorization": "Bearer wrong"}).status_code == 403
        assert client.get("/api/health").json()["ok"]
    finally:
        s.cron_secret = old


def test_storage_round_trip():
    from app.storage import get_storage
    from app.models import Family
    with SessionLocal() as db:
        fam = Family(name="Storage test family", is_synthetic=True)
        db.add(fam)
        db.commit()
        fid = fam.id
    st = get_storage()
    path = st.save(fid, "sample.pdf", b"%PDF-1.4 test bytes")
    assert st.read(path) == b"%PDF-1.4 test bytes"
    assert st.signed_url(path, 1).startswith(("/api/documents/1/file?token=", "http"))


def test_registration_switch(client):
    s = get_settings()
    s.allow_registration = False
    try:
        r = client.post("/api/auth/register", json={"family_name": "X", "full_name": "Y", "email": "closed@example.com",
                                                    "password": "LongEnough1!"})
        assert r.status_code == 403
    finally:
        s.allow_registration = True
