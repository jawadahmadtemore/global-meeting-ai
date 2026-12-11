from functools import lru_cache
from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")
    telegram_bot_token: str = ""
    admin_telegram_ids: str = ""
    allowed_telegram_ids: str = ""
    database_url: str = "sqlite+aiosqlite:///./global_meeting_ai.db"
    redis_url: str = ""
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
    default_language: str = "en"
    retention_days: int = 90
    run_migrations: bool = False
    bot_name_in_meeting: str = "Global Meeting AI (recording & transcribing with consent)"
    max_audio_mb: int = 25

    @field_validator("database_url")
    @classmethod
    def normalize_db(cls, v: str) -> str:
        if v.startswith("postgres://"):
            v = v.replace("postgres://", "postgresql://", 1)
        if v.startswith("postgresql://"):
            v = v.replace("postgresql://", "postgresql+asyncpg://", 1)
        return v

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
            "telegram_bot_token": bool(self.telegram_bot_token),
            "openai_api_key": bool(self.openai_api_key),
            "recall_api_key": bool(self.recall_api_key),
            "recall_webhook_secret": bool(self.recall_webhook_secret),
            "database_url": bool(self.database_url),
            "public_base_url": bool(self.public_base_url),
            "run_mode": self.run_mode,
            "environment": self.environment,
        }

@lru_cache
def get_settings() -> Settings:
    return Settings()
