# CareCircle – Family Health Companion

AI-powered family healthcare management platform (PRD v1.1, `Family_Health_Companion_PRD_v1.1.pdf`).
A family health-records and wellness tool — **not an AI doctor**.

**Try it:** open the live site and click **"Try the demo — no sign-up"**. You get your own private copy of a made-up family (the Khans), deleted after 24 hours.

## Why it matters (business value)

In Pakistan and much of South Asia, families carry paper prescriptions — often handwritten, partly in Urdu — from doctor to doctor. Nobody has the full picture: which medicines from which doctor, last results, what runs in the family. CareCircle turns that paper into one family health history and uses it before and after every doctor visit.

| Who | Why they would use or pay for it |
|---|---|
| **Families** (the carer who manages parents' and children's health) | One place for everyone's records; ready "points to discuss" before each visit; food guidance that respects medicines, allergies and ages. |
| **Health insurers / takaful, employers' health benefits** | Better-prepared members, fewer missed follow-ups, early nudges from family history → lower claims; a white-label member app. |
| **Clinics and hospital chains** | Patients arrive with an organised summary and medicine list; handwritten prescriptions become structured data. |
| **Pharmacies** | Medicine-and-food guidance and refill reminders around the prescriptions they fill. |

What makes it different: it reads **handwritten Urdu prescriptions** (three readings, compared, matched to real Pakistani brands), builds **family history from a family tree**, and keeps every AI step **traceable and safety-checked**.

## How the agents work together

```mermaid
flowchart LR
  U[User uploads prescription / report] --> O{Orchestrator<br/>LangGraph}
  O --> DI[Document Intelligence<br/>read · zoom · 3 readings · Urdu]
  DI -->|user checks & confirms| MR[Medical Records<br/>save verified data]
  MR --> N[Nutrition<br/>results + medicine–nutrient guidance]
  N --> PC[Preventive Care<br/>safety check]
  PC --> NT[Notification]
  S[Daily scheduler] --> O
  O --> VS[Visit Summary<br/>discussion points for doctor]
  MR -. family tree history .-> VS
  O --> W[Weather<br/>general precautions]
  W --> NT
  VS --> PC
```

Each arrow is a hand-off recorded in **Agent activity**: which agent ran, which model, every tool call, tokens, time and errors.

## Safety and cost controls

- No diagnosis, prescribing or dosing: every AI sentence passes a rule-based check plus an AI reviewer (Preventive Care Agent) before anyone sees it.
- Nothing extracted by AI is saved until the user checks and confirms it; sources are labelled (doctor-documented, AI-extracted, user-confirmed).
- Food guidance comes only from a curated, cited reference table; unknown medicines get no guidance.
- `AGENT_MAX_ITERATIONS` caps AI calls per agent step; `AGENT_TIMEOUT_SECONDS` caps a workflow; retries + fallback model.
- Rate limits per family (AI actions) and per IP (sign-in, demo); `ALLOW_REGISTRATION` / `DEMO_LOGIN_ENABLED` switches.
- Family-level data isolation on every query; audit log; private file storage with short-lived links.
- The API key and gateway address live only in environment settings — never in the code, the browser, or logs.

## What's inside

| Part | Tech | Folder |
|---|---|---|
| Frontend | Next.js 16, React 19, TypeScript, Tailwind (shadcn-style components) | `frontend/` |
| Backend API | Python 3.12, FastAPI, SQLAlchemy | `backend/app/` |
| Agents | LangGraph workflows + 7 agents | `backend/app/workflows.py`, `backend/app/agents/` |
| LLM | Claude via the SSI **LiteLLM** gateway (OpenAI-compatible), fully configurable | `backend/app/llm.py` |
| Database | PostgreSQL 16 in Docker (same schema runs on Supabase Postgres) | `docker-compose.yml` |
| Storage | Private local folder, or Supabase Storage (`STORAGE_PROVIDER=supabase`) | `backend/app/storage.py` |

### Agents (PRD §7)
Orchestrator · Document Intelligence · Medical Records · Visit Summary · Nutrition · Weather · Preventive Care · Notification.
Every agent step is logged in `agent_runs` with model, tokens, latency and the full tool trace (see **Agent activity** in the app).

### Workflows
1. **Document extraction** – upload → AI reads it → *Needs your check*.
2. **Verification** – user confirms → records saved → food suggestions (results + medicine–nutrient guidance) → safety check → notification.
3. **Visit Brief** – records + family tree + medicines + preventive schedule → brief with discussion checklist → safety check → notification; PDF export; post-visit capture carries undiscussed points forward.
4. **Weekly family menu** – one menu for all ages, allergen/diet/medicine validator, member notes, grocery list, PDF.
5. **Daily** (scheduler at `DAILY_RUN_HOUR`, or `POST /api/cron/daily` with `X-Cron-Secret`) – briefs for visits within 24 h, appointment/follow-up/medicine reminders, weather precautions, preventive info, weekly menu on menu day.

## Run it locally (Windows)

Prerequisites: Docker Desktop, Python 3.12, Node.js 20+.

```powershell
docker compose up -d
```

```powershell
cd backend; .venv\Scripts\python.exe -m app.seed --demo
```

Start the API (port 8001, this PC only) and the web app (port 3001, open to the home network). Ports 3000/8000 are used by other Docker containers on this machine:

```powershell
backend\.venv\Scripts\python.exe -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8001
```

```powershell
npm --prefix frontend run dev -- --hostname 0.0.0.0 --port 3001
```

The browser only talks to the web app; `/api/*` is forwarded to the backend (`frontend/next.config.ts`), so the backend is never exposed to the network.

### Use it on your phone (same Wi-Fi)

1. Allow port 3001 in Windows Firewall (the Wi-Fi is set to *Public*; needs an administrator PowerShell). Remove the rule later with `Remove-NetFirewallRule -DisplayName "CareCircle (3001)"`.
2. On the phone, open `http://192.168.1.3:3001` (this PC's Wi-Fi address; check it with `ipconfig` if it changes, and update `ALLOWED_DEV_ORIGINS` in `frontend/.env.local`).
3. Optional: browser menu → *Add to Home screen* to install it like an app.

Only works on the same network. Using it away from home needs the app hosted online.

Open http://localhost:3001 and sign in with the synthetic demo account (email and password are in `backend/app/seed.py`).

First-time setup on a new machine: `python -m venv backend\.venv`, `backend\.venv\Scripts\pip install -r backend\requirements.txt`, `npm --prefix frontend install`, copy `backend/.env.example` to `backend/.env` and set `JWT_SECRET` and `CRON_SECRET`.

## Connect Claude (LiteLLM)

Put your personal key in `backend/.env` (never commit it):

```
AI_PROVIDER=litellm
AI_BASE_URL=<LiteLLM gateway URL from the Agent-A-Thon organisers>
AI_API_KEY=<your LiteLLM key>
AI_MODEL_MAIN=claude-sonnet-5-5
AI_MODEL_FAST=claude-haiku
```

Restart the backend, then **Settings → Test connection**. Each agent can be pointed at another model with `AI_MODEL_<AGENT>` (e.g. `AI_MODEL_DOCUMENT`). Without a key the app runs in **offline mock mode**: deterministic extraction/text for the synthetic demo documents, so everything still works end to end.

## Handwritten and Urdu prescriptions

For photos, scans and handwritten PDFs the Document Agent:
1. Reads the whole page once, including Urdu instructions (Urdu as written + English translation, with a glossary of common prescription words and the `1+0+1` / circled-number shorthand).
2. Finds each medicine on the page, crops it at high resolution and reads the crop again (`DOC_READ_PASSES`, default 3 readings in total).
3. Compares the readings: the majority name wins, every reading is kept, and each is fuzzy-matched against the medicine brand list (e.g. "Milgesic" → **Wilgesic**, orphenadrine + paracetamol). The instruction reading most readings agree on is used.
4. Shows "please check" warnings separately from background notes, and captures vitals (e.g. BP).

On the review screen each medicine shows how many readings agree, the matching brand and its generic name, alternative readings you can tap, and the Urdu text next to its translation. Nothing is saved until you confirm. **Read again** also works on saved documents: confirming the new reading replaces what was saved from that document.

## Hackathon demo script

0. Login page → **Try the demo — no sign-up** (or sign in with the local demo account from `backend/app/seed.py`). Hover the ⓘ next to any menu item for what it does.
1. Documents → *Try a sample* → **Lab report – low vitamin D · Ahmed Khan**.
2. Open it → check fields → **I checked this — save to history** → food suggestions for low vitamin D.
3. *Try a sample* → **Prescription – metformin and omeprazole** → verify → metformin → vitamin B12 guidance; omeprazole → B12/magnesium. (With your own handwritten Urdu prescription, show the 3 readings, brand match and Urdu → English translation.)
4. Dashboard → Ayesha's cardiology visit → **Prepare discussion points** (symptoms, open follow-up, logged dizziness, potassium question for her blood-pressure medicine, father's heart attack/hypertension) → **Download to show the doctor**.
5. Weekly menu → **Create this week's menu** (no peanuts for Bilal, toddler notes for Zara, diabetes note for Ahmed).
6. Dashboard → **Run today's agents now** → Notifications, then **Agent activity** to show every agent hand-off and tool call.

## Tests

```powershell
cd backend; .venv\Scripts\python.exe -m pytest -q
```

End-to-end API tests (re-seed the demo family): family tree history, upload → extract → verify → nutrition, medicine conflicts and unknown medicines, Visit Brief + carry-forward + PDF, weekly menu allergen rules, daily workflow + agent log, family-level data isolation.

## Deploying (public URL)

**Live:** website https://carecircle-gold.vercel.app · backend https://carecircle-fnte.vercel.app (health: `/api/health`).

**Current setup — everything on Vercel (free, no card) + Neon:**

| Part | Vercel project | Settings |
|---|---|---|
| Website | root directory `frontend` | `NEXT_PUBLIC_API_URL` = backend address |
| Backend (serverless mode) | root directory `backend` (FastAPI, `index.py`, region `sin1`) | `DATABASE_URL`, `AI_BASE_URL`, `AI_API_KEY`, `AI_PROVIDER`, `AI_MODEL_MAIN`, `AI_MODEL_FAST`, `FRONTEND_URL`, `JWT_SECRET`, `CRON_SECRET`, `ENVIRONMENT` |
| Database | Neon free Postgres (Singapore) | tables are created on first start |

On Vercel the backend runs AI work inside each request, keeps uploaded files and jobs in Postgres, and runs the daily agents via Vercel Cron (`backend/vercel.json`, 07:00 Pakistan time). Rate limits are kept per running instance, so on serverless they are approximate.

**Alternative — always-on server (Docker):**

| Part | Host | Notes |
|---|---|---|
| Website + public URL | **Vercel** (root directory `frontend`) | Set `BACKEND_INTERNAL_URL` to the backend URL; the browser only talks to the website, which forwards `/api/*`. |
| Backend | **Render** free web service via `render.yaml` (Docker, `backend/Dockerfile`) | Secret settings: `DATABASE_URL`, `AI_BASE_URL`, `AI_API_KEY`, `FRONTEND_URL`, `BACKEND_URL`. Health check `/api/health`. |
| Database | **Neon** free Postgres | Paste its connection string as `DATABASE_URL`; tables are created on first start. |
| Keep-awake | `.github/workflows/keep-awake.yml` | Set the repo variable `BACKEND_URL`; pings the backend every 10 minutes so the free plan does not sleep. |

Long agent work (discussion points, weekly menu, daily run, document reading) runs as background jobs, so no web request waits more than a few seconds. CI (`.github/workflows/ci.yml`) runs the backend tests (offline AI mode) and the frontend lint + build on every push.

## Not done yet / known limits

- With the LiteLLM key set, the end-to-end tests take about 1.5 minutes (about 5 seconds in mock mode). Long outputs (document reading, weekly menu) request up to 8,000 output tokens; a cut-off answer is retried, then falls back to the fast model.
- Supabase: Postgres schema is compatible and Supabase Storage is implemented, but neither is connected or tested; auth is local JWT (Supabase Auth not wired).
- Notifications: in-app + email (console or SMTP). Web Push and WhatsApp not built.
- The medicine–nutrient and preventive reference data is illustrative and **must be reviewed by a clinician/pharmacist** before real use.
- Use synthetic data only until a privacy/regulatory review is done (PRD §10).
