from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from app import __version__

BACKEND_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=BACKEND_ROOT / ".env",
        env_file_encoding="utf-8",
        env_prefix="KS_",
        extra="ignore",
    )

    app_name: str = "Karigar Saathi API"
    version: str = __version__
    environment: Literal["development", "test", "production"] = "development"
    log_level: str = "INFO"
    api_prefix: str = "/api"
    cors_origins: str = "http://localhost:5173"
    rate_limit_per_minute: int = Field(default=120, ge=1)
    max_request_bytes: int = Field(default=1_048_576, ge=1024)
    session_ttl_minutes: int = Field(default=360, ge=5)
    max_sessions: int = Field(default=1000, ge=1)
    max_turns_per_session: int = Field(default=200, ge=10)

    token_ttl_hours: int = Field(default=168, ge=1, le=720)
    account_store: Literal["database", "memory"] = "database"
    auto_create_tables: bool = False

    llm_mode: Literal["auto", "always", "off"] = "auto"
    llm_model: str = "gemini-3.6-flash"
    llm_timeout_seconds: float = Field(default=12.0, gt=0)

    stt_provider: Literal["auto", "groq", "faster_whisper", "bhashini", "none"] = "auto"
    stt_model: str = "whisper-large-v3"
    stt_local_model: str = "small"
    stt_timeout_seconds: float = Field(default=20.0, gt=0)
    max_audio_bytes: int = Field(default=5_242_880, ge=10_000)
    max_audio_seconds: int = Field(default=30, ge=5, le=120)

    ocr_enabled: bool = True
    ocr_languages: str = "eng+hin"
    ocr_timeout_seconds: int = Field(default=30, ge=5, le=120)
    ocr_max_concurrent: int = Field(default=2, ge=1, le=8)
    document_max_bytes: int = Field(default=8_000_000, ge=100_000, le=20_000_000)
    document_max_pages: int = Field(default=3, ge=1, le=10)
    documents_per_session: int = Field(default=12, ge=1, le=50)

    tts_enabled: bool = True
    tts_model: str = "gemini-3.8-flash-lite-tts"
    tts_voice: str = "Kore"
    tts_timeout_seconds: float = Field(default=20.0, gt=0)
    tts_max_chars: int = Field(default=600, ge=50, le=2000)
    tts_per_minute: int = Field(default=20, ge=1)

    database_url: str = f"sqlite:///{BACKEND_ROOT / 'karigar_saathi.db'}"
    rules_dir: Path = BACKEND_ROOT / "rules"

    supabase_url: str | None = None
    supabase_service_role_key: SecretStr | None = None
    supabase_storage_bucket: str = "documents"

    jwt_secret: SecretStr | None = None
    gemini_api_key: SecretStr | None = None
    groq_api_key: SecretStr | None = None
    bhashini_user_id: SecretStr | None = None
    bhashini_api_key: SecretStr | None = None
    bhashini_inference_key: SecretStr | None = None
    bhashini_pipeline_id: str = "64392f96daac500b55c543cd"
    bhashini_enabled: bool = True
    bhashini_timeout_seconds: float = Field(default=20.0, gt=0)
    sarvam_api_key: SecretStr | None = None

    @field_validator(
        "supabase_service_role_key",
        "jwt_secret",
        "gemini_api_key",
        "groq_api_key",
        "bhashini_user_id",
        "bhashini_api_key",
        "bhashini_inference_key",
        "sarvam_api_key",
        "supabase_url",
        mode="before",
    )
    @classmethod
    def _blank_is_unset(cls, value: object) -> object:
        return None if isinstance(value, str) and not value.strip() else value

    @field_validator("database_url", mode="before")
    @classmethod
    def _psycopg_driver(cls, value: object) -> object:
        if not isinstance(value, str):
            return value
        url = value.strip()
        for prefix in ("postgres://", "postgresql://"):
            if url.startswith(prefix):
                return "postgresql+psycopg://" + url[len(prefix) :]
        return url

    @field_validator("environment", mode="before")
    @classmethod
    def _lower_environment(cls, value: object) -> object:
        return value.strip().lower() if isinstance(value, str) else value

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def bhashini_configured(self) -> bool:
        ulca = self.bhashini_user_id is not None and self.bhashini_api_key is not None
        return self.bhashini_enabled and (ulca or self.bhashini_inference_key is not None)

    @property
    def is_production(self) -> bool:
        return self.environment == "production"

    def integrations(self) -> dict[str, bool]:
        return {
            "supabase_storage": bool(self.supabase_url and self.supabase_service_role_key),
            "gemini": self.gemini_api_key is not None,
            "groq": self.groq_api_key is not None,
            "bhashini": self.bhashini_configured,
            "sarvam": self.sarvam_api_key is not None,
        }


@lru_cache
def get_settings() -> Settings:
    return Settings()
