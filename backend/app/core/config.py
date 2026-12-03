from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=Path(__file__).resolve().parents[2] / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_name: str = "SignAI API"
    app_env: Literal["development", "test", "production"] = "development"
    secret_key: str = "change-me-in-development-only"
    database_url: str | None = None
    migration_database_url: str | None = None
    # Leave empty for the same-origin SPA/API deployment; populate only for split origins.
    frontend_origins: list[str] = Field(default_factory=list)
    cookie_secure: bool = True
    cookie_samesite: Literal["lax", "strict", "none"] = "none"
    cookie_domain: str | None = None
    session_ttl_hours: int = 24
    csrf_ttl_hours: int = 24

    recognition_model_path: str | None = None
    recognition_labels_path: str | None = None
    recognition_language: str = "ISL"
    confidence_threshold: float = 0.60
    stable_frame_count: int = 3
    vocabulary: list[str] = Field(default_factory=list)

    llm_provider: Literal["groq", "ollama"] = "groq"
    groq_api_key: str | None = None
    groq_model: str = "openai/gpt-oss-20b"
    groq_timeout_seconds: float = 15.0
    ollama_base_url: str | None = None
    ollama_model: str | None = None

    cartesia_api_key: str | None = None
    cartesia_model_id: str | None = None
    cartesia_voice_id: str | None = None
    cartesia_version: str = "2026-08-14"
    tts_timeout_seconds: float = 15.0
    tts_max_chars: int = 1000
    log_level: str = "INFO"

    @field_validator("frontend_origins", "vocabulary", mode="before")
    @classmethod
    def parse_csv(cls, value):
        if value is None or value == "":
            return []
        if isinstance(value, str):
            return [part.strip() for part in value.split(",") if part.strip()]
        return value

    @field_validator("app_env", mode="before")
    @classmethod
    def normalize_app_env(cls, value):
        value = str(value).lower()
        return "production" if value in {"prod", "production"} else value

    @field_validator("confidence_threshold")
    @classmethod
    def threshold_range(cls, value: float) -> float:
        if not 0 <= value <= 1:
            raise ValueError("confidence threshold must be between 0 and 1")
        return value

    @field_validator("stable_frame_count")
    @classmethod
    def valid_stable_count(cls, value: int) -> int:
        if not 1 <= value <= 10:
            raise ValueError("stable frame count must be between 1 and 10")
        return value

    @model_validator(mode="after")
    def production_cookie_secret(self):
        if self.app_env == "production" and (
            self.secret_key == "change-me-in-development-only"
            or len(self.secret_key) < 32
        ):
            raise ValueError("Production SECRET_KEY must be a unique value of at least 32 characters")
        if self.app_env == "production" and self.cookie_samesite == "none" and not self.cookie_secure:
            raise ValueError("SameSite=None session cookies require COOKIE_SECURE=true")
        return self

    @property
    def auth_configured(self) -> bool:
        return bool(
            self.database_url
            and self.secret_key != "change-me-in-development-only"
            and len(self.secret_key) >= 32
        )

    @property
    def confidence_threshold_is_explicit(self) -> bool:
        """Whether CONFIDENCE_THRESHOLD was supplied as an intentional override."""
        return "confidence_threshold" in self.model_fields_set


@lru_cache
def get_settings() -> Settings:
    return Settings()
