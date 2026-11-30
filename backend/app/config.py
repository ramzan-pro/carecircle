"""Application settings. Everything provider-specific comes from environment variables (PRD §8.1–8.2)."""
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=BACKEND_DIR / ".env", env_file_encoding="utf-8", extra="ignore")

    # --- LLM gateway (LiteLLM, OpenAI-compatible) ---
    ai_provider: str = "litellm"  # litellm | openai_compatible | mock
    ai_base_url: str = ""  # LiteLLM gateway URL — set in backend/.env or the host's secret settings, not in code
    ai_api_key: str = ""
    ai_model_main: str = "claude-sonnet-5-5"
    ai_model_fast: str = "claude-haiku"
    ai_model_orchestrator: str = ""
    ai_model_document: str = ""
    ai_model_visit_summary: str = ""
    ai_model_nutrition: str = ""
    ai_model_preventive_care: str = ""
    ai_model_weather: str = ""
    ai_model_notification: str = ""
    ai_temperature: float = 0.2
    ai_max_tokens: int = 4096
    ai_request_timeout_seconds: int = 60
    ai_max_retries: int = 2
    ai_fallback_model: str = ""

    # --- Database ---
    database_url: str = "postgresql+psycopg://fhc:fhc_local_dev@localhost:5433/family_health"

    # --- Auth ---
    auth_provider: str = "local"  # local | supabase (later)
    jwt_secret: str = "change-me-in-env"
    jwt_expiry_minutes: int = 60 * 12

    # --- Hosting mode ---
    # "server": one always-on process (Docker, Render, this PC) — long AI work runs in the background.
    # "serverless": Vercel functions — AI work runs inside the request, files go in the database,
    #               the daily agents are started by Vercel Cron. Auto-selected when VERCEL=1.
    vercel: str = ""  # set by Vercel itself
    hosting_mode: str = ""  # server | serverless (empty = auto)
    max_upload_mb: int = 0  # 0 = auto: 15 MB on a server, 4 MB on Vercel (its request size limit)

    # --- Storage ---
    storage_provider: str = ""  # local | db | supabase (empty = local on a server, db on Vercel)
    storage_bucket: str = "family-health-documents"
    local_storage_dir: str = str(BACKEND_DIR / "storage")
    supabase_url: str = ""
    supabase_service_role_key: str = ""
    signed_url_ttl_seconds: int = 300

    # --- Weather ---
    weather_provider: str = "open-meteo"  # open-meteo | mock
    weather_api_key: str = ""

    # --- Notifications ---
    notification_provider: str = "console"  # console | smtp
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    email_from: str = "CareCircle <noreply@carecircle.local>"

    # --- Agents / features ---
    # Document reading accuracy (handwritten prescriptions)
    doc_read_passes: int = 3  # total independent readings of each medicine (1 = no re-reading)
    doc_zoom_handwriting: bool = True  # locate each medicine, crop it at high resolution and re-read the crop
    doc_zoom_render_scale: float = 4.0  # PDF render scale for crops (4 ≈ 290 dpi)

    agent_max_iterations: int = 10  # max AI model calls one agent step may make (cost / runaway guard)
    agent_timeout_seconds: int = 180  # a workflow stops starting new steps after this many seconds

    # Abuse / cost protection for the public site
    rate_limit_ai_per_hour: int = 40  # AI-heavy actions (uploads, discussion points, menus, daily run) per family
    rate_limit_auth_per_minute: int = 10  # sign-in / sign-up / demo attempts per IP
    allow_registration: bool = True
    demo_login_enabled: bool = True  # "Try the demo" creates a private synthetic family per visitor
    demo_family_ttl_hours: int = 24  # demo families older than this are deleted
    enable_weather_agent: bool = True
    enable_nutrition_agent: bool = True
    enable_proactive_notifications: bool = True
    enable_visit_summary_agent: bool = True
    enable_weekly_meal_menu: bool = True
    weekly_menu_day: str = "sunday"
    visit_brief_lead_hours: int = 24
    enable_scheduler: bool = True
    daily_run_hour: int = 7
    cron_secret: str = "change-me-in-env"

    frontend_url: str = "http://localhost:3000"
    backend_url: str = "http://localhost:8000"
    environment: str = "development"

    def model_for(self, agent: str) -> str:
        """Model for an agent: its own setting, else the role default (main or fast)."""
        own = getattr(self, f"ai_model_{agent}", "") or ""
        if own:
            return own
        fast_agents = {"weather", "notification"}
        return self.ai_model_fast if agent in fast_agents else self.ai_model_main

    @property
    def serverless(self) -> bool:
        return (self.hosting_mode or ("serverless" if self.vercel else "server")) == "serverless"

    @property
    def storage(self) -> str:
        # serverless hosts have no lasting, writable disk: "local" cannot work there, so use the database
        if self.serverless and self.storage_provider in ("", "local"):
            return "db"
        return self.storage_provider or "local"

    @property
    def upload_limit_mb(self) -> int:
        return self.max_upload_mb or (4 if self.serverless else 15)

    @property
    def scheduler_on(self) -> bool:
        return self.enable_scheduler and not self.serverless

    @property
    def sqlalchemy_url(self) -> str:
        """Hosted Postgres (Neon, Supabase, Render) gives postgres:// URLs; use the psycopg 3 driver."""
        u = self.database_url
        for prefix in ("postgres://", "postgresql://"):
            if u.startswith(prefix):
                return "postgresql+psycopg://" + u[len(prefix):]
        return u

    @property
    def cors_origins(self) -> list[str]:
        return [o.strip().rstrip("/") for o in self.frontend_url.split(",") if o.strip()]

    @property
    def llm_enabled(self) -> bool:
        return self.ai_provider != "mock" and bool(self.ai_api_key) and bool(self.ai_base_url)

    @property
    def fallback_model(self) -> str:
        return self.ai_fallback_model or self.ai_model_fast


@lru_cache
def get_settings() -> Settings:
    return Settings()
