from functools import lru_cache
from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from app.core.database_url import normalize_database_url

VERSION = "2.0.0"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")
    telegram_bot_token: str = ""
    admin_telegram_ids: str = ""
    allowed_telegram_ids: str = ""
    database_url: str = "sqlite+aiosqlite:///./global_meeting_ai.db"
    database_ssl: bool = False
    redis_url: str = ""
    # AI provider: auto (Gemini if key present, else OpenAI) | gemini | openai
    ai_provider: str = "auto"
    google_api_key: str = ""
    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.0-flash"
    openai_api_key: str = ""
    openai_transcribe_model: str = "whisper-1"
    openai_chat_model: str = "gpt-4o-mini"
    recall_api_key: str = ""
    recall_api_base_url: str = "https://us-east-1.recall.ai/api/v1"
    recall_webhook_secret: str = ""
    public_base_url: str = ""
    run_mode: str = "combined"  # bot|api|combined
    host: str = "0.0.0.0"
    port: int = 8000
    environment: str = "production"
    log_level: str = "INFO"
    summary_interval_minutes: int = 5
    default_language: str = "ps"
    retention_days: int = 90
    run_migrations: bool = False
    bot_name_in_meeting: str = "Global Meeting AI (recording & transcribing with consent)"
    max_audio_mb: int = 25
    reminder_hours_before: int = 24
    timezone: str = "Asia/Kabul"
    pdf_font_path: str = ""
    # Web admin panel
    admin_username: str = "admin"
    admin_initial_password: str = ""
    admin_password_hash: str = ""
    session_secret: str = ""
    admin_session_hours: int = 12
    max_meeting_minutes: int = 180

    @model_validator(mode="before")
    @classmethod
    def _normalize_db(cls, data):
        if isinstance(data, dict):
            url = data.get("database_url") or data.get("DATABASE_URL")
            if url:
                cleaned, ssl = normalize_database_url(str(url))
                data = dict(data)
                data["database_url"] = cleaned
                if ssl:
                    data["database_ssl"] = True
        return data

    @model_validator(mode="after")
    def _validate(self):
        if self.run_mode not in ("bot", "api", "combined"):
            raise ValueError(f"Invalid RUN_MODE={self.run_mode!r} (use bot|api|combined)")
        if not (1 <= self.summary_interval_minutes <= 120):
            raise ValueError("SUMMARY_INTERVAL_MINUTES must be 1..120")
        if self.environment == "production" and self.admin_initial_password and len(self.admin_initial_password) < 10:
            raise ValueError("ADMIN_INITIAL_PASSWORD must be at least 10 characters")
        return self

    @property
    def gemini_key(self) -> str:
        return self.google_api_key or self.gemini_api_key

    @property
    def resolved_ai_provider(self) -> str:
        """'gemini', 'openai', or '' when no AI key is configured."""
        choice = (self.ai_provider or "auto").strip().lower()
        if choice == "gemini":
            return "gemini" if self.gemini_key else ""
        if choice == "openai":
            return "openai" if self.openai_api_key else ""
        if self.gemini_key:
            return "gemini"
        if self.openai_api_key:
            return "openai"
        return ""

    @property
    def admin_ids(self) -> set[int]:
        return {int(x) for x in self.admin_telegram_ids.replace(";", ",").split(",") if x.strip().isdigit()}

    @property
    def allowed_ids(self) -> set[int]:
        return {int(x) for x in self.allowed_telegram_ids.replace(";", ",").split(",") if x.strip().isdigit()}

    def is_admin(self, uid: int) -> bool:
        return uid in self.admin_ids

    def is_allowed(self, uid: int) -> bool:
        return (not self.allowed_ids) or uid in self.allowed_ids or uid in self.admin_ids

    def config_status(self) -> dict:
        return {
            "version": VERSION,
            "telegram_bot_token": bool(self.telegram_bot_token),
            "ai_provider": self.resolved_ai_provider or "NOT SET",
            "google_api_key (Gemini)": bool(self.gemini_key),
            "openai_api_key": bool(self.openai_api_key),
            "recall_api_key": bool(self.recall_api_key),
            "recall_webhook_secret": bool(self.recall_webhook_secret),
            "database_url": bool(self.database_url),
            "database_ssl": self.database_ssl,
            "public_base_url": bool(self.public_base_url),
            "run_mode": self.run_mode,
            "admin_panel_configured": bool(self.admin_initial_password or self.admin_password_hash),
            "environment": self.environment,
        }


@lru_cache
def get_settings() -> Settings:
    return Settings()
