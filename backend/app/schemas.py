import re
from datetime import datetime, timezone
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator


def normalize_speech_language(value: str | None) -> str | None:
    if value is None:
        return None
    normalized = value.strip()
    if not normalized:
        return None
    if not re.fullmatch(r"[A-Za-z]{2,3}(?:-[A-Za-z0-9]{2,8})*", normalized):
        raise ValueError("Use a valid language code such as en or en-GB")
    return normalized


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    email: EmailStr
    display_name: str | None
    is_active: bool
    created_at: datetime


class RegisterIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email: EmailStr
    password: str = Field(min_length=12, max_length=128)
    password_confirmation: str = Field(min_length=12, max_length=128)
    display_name: str | None = Field(default=None, max_length=120)

    @field_validator("password_confirmation")
    @classmethod
    def passwords_must_match(cls, value: str, info) -> str:
        if "password" in info.data and value != info.data["password"]:
            raise ValueError("Passwords do not match")
        return value


class LoginIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class AuthResponse(BaseModel):
    user: UserOut


class RecognitionConfig(BaseModel):
    language: str
    vocabulary: list[str]
    confidence_threshold: float
    feature_dimensions: int = 129
    architecture: str = "browser_mediapipe_landmarks"
    model_available: bool
    detail: str | None = None


class RecognitionStatus(BaseModel):
    available: bool
    model_loaded: bool
    model_version: str | None = None
    reason: str | None = None
    vocabulary: list[str]


class RefineIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    language: str = Field(min_length=1, max_length=32)
    confirmed_labels: list[str] = Field(min_length=1, max_length=100)
    uncertainties: list[float | None] = Field(default_factory=list, max_length=100)
    corrections: list[str] = Field(default_factory=list, max_length=100)

    @field_validator("uncertainties")
    @classmethod
    def uncertainty_values(cls, values: list[float | None]) -> list[float | None]:
        if any(value is not None and not 0 <= value <= 1 for value in values):
            raise ValueError("uncertainty values must be between 0 and 1")
        return values

    @field_validator("confirmed_labels", "corrections")
    @classmethod
    def nonempty_labels(cls, values: list[str]) -> list[str]:
        if any(not label.strip() for label in values):
            raise ValueError("labels must not be empty")
        return [label.strip() for label in values]


class RefineOut(BaseModel):
    original_labels: list[str]
    proposed_text: str
    uncertainty: float = Field(ge=0, le=1)
    explanation: str
    latency_ms: float | None = Field(default=None, ge=0)


class SessionCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    language: str = Field(min_length=1, max_length=32)
    labels: list[str] = Field(default_factory=list, max_length=500)
    confidences: list[float | None] = Field(default_factory=list, max_length=500)
    corrections: list[str] = Field(default_factory=list, max_length=500)
    generated_text: str | None = Field(default=None, max_length=5000)
    model_version: str | None = Field(default=None, max_length=200)
    started_at: datetime | None = None
    completed_at: datetime | None = None

    @field_validator("confidences")
    @classmethod
    def confidence_values(cls, values: list[float | None]) -> list[float | None]:
        if any(value is not None and not 0 <= value <= 1 for value in values):
            raise ValueError("confidence values must be between 0 and 1")
        return values

    @field_validator("labels", "corrections")
    @classmethod
    def normalize_session_labels(cls, values: list[str]) -> list[str]:
        if any(not label.strip() for label in values):
            raise ValueError("labels must not be empty")
        return [label.strip() for label in values]

    @field_validator("started_at", "completed_at")
    @classmethod
    def normalize_utc_timestamp(cls, value: datetime | None) -> datetime | None:
        if value is None:
            return None
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("timestamps must include a timezone and be UTC")
        return value.astimezone(timezone.utc)


class SessionOut(SessionCreate):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    user_id: UUID
    created_at: datetime


class SessionPage(BaseModel):
    items: list[SessionOut]
    page: int
    page_size: int
    total: int
    has_next: bool


class SettingsOut(BaseModel):
    display_name: str | None
    recognition_language: str
    preferred_voice: str | None
    speech_language: str | None
    speech_enabled: bool
    session_history_enabled: bool
    theme: Literal["system", "light", "dark"]


class SettingsPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    display_name: str | None = Field(default=None, max_length=120)
    recognition_language: str | None = Field(default=None, min_length=1, max_length=32)
    preferred_voice: str | None = Field(default=None, max_length=200)
    speech_language: str | None = Field(default=None, max_length=32)
    speech_enabled: bool | None = None
    session_history_enabled: bool | None = None
    theme: Literal["system", "light", "dark"] | None = None

    @field_validator("speech_language", mode="before")
    @classmethod
    def speech_language_code(cls, value: str | None) -> str | None:
        return normalize_speech_language(value)


class SpeakIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    text: str = Field(min_length=1, max_length=1000)
    voice_id: str | None = Field(default=None, max_length=200)
    language: str | None = Field(default=None, max_length=32)

    @field_validator("language", mode="before")
    @classmethod
    def speech_language_code(cls, value: str | None) -> str | None:
        return normalize_speech_language(value)


class Availability(BaseModel):
    configured: bool
    available: bool
    reason: str | None = None


class ReadyOut(BaseModel):
    ready: bool
    database: Availability
    recognition: Availability
    llm: Availability
    tts: Availability