from __future__ import annotations

import uuid

import pytest
from httpx import ASGITransport, AsyncClient
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.db import Base, SessionLocal, engine
from app.core.config import get_settings
from app.core.security import verify_password
from app.main import app
from app.models import User
from app.schemas import SettingsPatch, SpeakIn


async def ensure_schema() -> async_sessionmaker[AsyncSession]:
    test_engine = engine
    session_factory = SessionLocal
    if test_engine is None or session_factory is None:
        pytest.skip("Set DATABASE_URL to an isolated test database")
    assert test_engine is not None and session_factory is not None
    async with test_engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    return session_factory


async def csrf_token(client: AsyncClient) -> str:
    response = await client.get("/api/v1/auth/csrf")
    assert response.status_code == 200
    return response.json()["csrf_token"]


async def register(client: AsyncClient, email: str) -> dict:
    token = await csrf_token(client)
    response = await client.post(
        "/api/v1/auth/register",
        headers={"X-CSRF-Token": token},
        json={
            "email": email,
            "password": "a-strong-test-passphrase-42",
            "password_confirmation": "a-strong-test-passphrase-42",
            "display_name": "Test Person",
        },
    )
    assert response.status_code == 201, response.text
    return response.json()["user"]


@pytest.mark.parametrize("language", ["en", "en-GB", "zh-Hant-TW"])
def test_tts_language_codes_accept_cartesia_language_and_locale_forms(language: str):
    assert SettingsPatch(speech_language=language).speech_language == language
    assert SpeakIn(text="Hello", language=language).language == language


@pytest.mark.parametrize("language", ["--", "en--GB", "English (UK)"])
def test_tts_language_codes_reject_malformed_values(language: str):
    with pytest.raises(ValidationError):
        SettingsPatch(speech_language=language)
    with pytest.raises(ValidationError):
        SpeakIn(text="Hello", language=language)


@pytest.mark.asyncio
async def test_auth_csrf_ownership_persistence_settings_and_request_ids(monkeypatch):
    session_factory = await ensure_schema()
    monkeypatch.setattr(get_settings(), "vocabulary", ["TEST_HELLO", "TEST_GOODBYE"])
    suffix = uuid.uuid4().hex
    first_email = f"first-{suffix}@example.com"
    second_email = f"second-{suffix}@example.com"

    async with (
        AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver") as first,
        AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver") as second,
    ):
        live = await first.get("/health/live")
        assert live.status_code == 200
        assert live.headers.get("x-request-id")

        missing_csrf = await first.post(
            "/api/v1/auth/register",
            json={
                "email": first_email,
                "password": "a-strong-test-passphrase-42",
                "password_confirmation": "a-strong-test-passphrase-42",
            },
        )
        assert missing_csrf.status_code == 403

        first_user = await register(first, first_email)
        assert first_user["email"] == first_email
        assert "signai_session" in first.cookies
        assert (await first.get("/api/v1/auth/me")).status_code == 200

        async with session_factory() as database:
            stored_user = await database.scalar(
                select(User).where(User.email == first_email)
            )
            assert stored_user is not None
            assert stored_user.password_hash.startswith("$argon2id$")
            assert verify_password(
                stored_user.password_hash,
                "a-strong-test-passphrase-42",
            )
            assert stored_user.password_hash != "a-strong-test-passphrase-42"

        duplicate_token = await csrf_token(second)
        duplicate = await second.post(
            "/api/v1/auth/register",
            headers={"X-CSRF-Token": duplicate_token},
            json={
                "email": first_email.upper(),
                "password": "a-strong-test-passphrase-42",
                "password_confirmation": "a-strong-test-passphrase-42",
            },
        )
        assert duplicate.status_code == 409

        bad_login_token = await csrf_token(second)
        bad_login = await second.post(
            "/api/v1/auth/login",
            headers={"X-CSRF-Token": bad_login_token},
            json={"email": first_email, "password": "incorrect-test-password"},
        )
        assert bad_login.status_code == 401
        assert bad_login.json()["detail"] == "Invalid email or password"

        second_user = await register(second, second_email)
        assert second_user["id"] != first_user["id"]
        assert (await second.get("/api/v1/sessions?page=1&page_size=5")).json()["total"] == 0

        session_token = await csrf_token(first)
        saved = await first.post(
            "/api/v1/recognition/sessions",
            headers={"X-CSRF-Token": session_token},
            json={
                "language": "ISL",
                "labels": ["TEST_HELLO"],
                "confidences": [0.9],
                "corrections": [],
                "generated_text": "Hello.",
                "model_version": "test-only",
                "started_at": "2026-10-20T10:00:00Z",
                "completed_at": "2026-10-20T10:00:08Z",
            },
        )
        assert saved.status_code == 201, saved.text
        session_id = saved.json()["id"]

        owner_read = await first.get(f"/api/v1/sessions/{session_id}")
        assert owner_read.status_code == 200
        assert owner_read.json()["user_id"] == first_user["id"]
        assert owner_read.json()["generated_text"] == "Hello."

        foreign_read = await second.get(f"/api/v1/sessions/{session_id}")
        assert foreign_read.status_code == 404
        foreign_delete_token = await csrf_token(second)
        foreign_delete = await second.delete(
            f"/api/v1/sessions/{session_id}",
            headers={"X-CSRF-Token": foreign_delete_token},
        )
        assert foreign_delete.status_code == 404
        page = await first.get("/api/v1/sessions?page=1&page_size=5")
        assert page.status_code == 200
        assert page.json()["total"] == 1
        assert page.json()["items"][0]["labels"] == ["TEST_HELLO"]

        wrong_language_token = await csrf_token(first)
        wrong_language = await first.patch(
            "/api/v1/settings",
            headers={"X-CSRF-Token": wrong_language_token},
            json={"recognition_language": "ASL"},
        )
        assert wrong_language.status_code == 422

        update_token = await csrf_token(first)
        settings = await first.patch(
            "/api/v1/settings",
            headers={"X-CSRF-Token": update_token},
            json={
                "theme": "dark",
                "speech_enabled": False,
                "speech_language": "en-GB",
                "session_history_enabled": False,
            },
        )
        assert settings.status_code == 200
        assert settings.json()["theme"] == "dark"
        assert settings.json()["speech_enabled"] is False
        assert settings.json()["speech_language"] == "en-GB"
        assert settings.json()["session_history_enabled"] is False

        disabled_history_token = await csrf_token(first)
        blocked_save = await first.post(
            "/api/v1/recognition/sessions",
            headers={"X-CSRF-Token": disabled_history_token},
            json={"language": "ISL", "labels": ["TEST_GOODBYE"]},
        )
        assert blocked_save.status_code == 403
        assert "was not saved" in blocked_save.json()["detail"]

        no_csrf_logout = await first.post("/api/v1/auth/logout")
        assert no_csrf_logout.status_code == 403

        delete_token = await csrf_token(first)
        deleted = await first.delete(
            f"/api/v1/sessions/{session_id}",
            headers={"X-CSRF-Token": delete_token},
        )
        assert deleted.status_code == 204
        assert (await first.get("/api/v1/sessions?page=1&page_size=5")).json()["total"] == 0

        logout_token = await csrf_token(first)
        logout = await first.post(
            "/api/v1/auth/logout",
            headers={"X-CSRF-Token": logout_token},
        )
        assert logout.status_code == 204
        assert (await first.get("/api/v1/auth/me")).status_code == 401


@pytest.mark.asyncio
async def test_health_reports_dependencies_without_claiming_optional_providers():
    await ensure_schema()
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver") as client:
        live = await client.get("/health/live")
        assert live.status_code == 200
        assert live.json() == {"status": "ok"}

        ready = await client.get("/health/ready")
        assert ready.status_code == 200
        assert ready.json()["database"]["available"] is True
        assert ready.json()["llm"]["available"] is False
        assert ready.json()["tts"]["available"] is False

        config = await client.get("/api/v1/recognition/config")
        assert config.status_code == 200
        assert config.json()["model_available"] is False
        assert config.json()["vocabulary"] == []


@pytest.mark.asyncio
async def test_unconfigured_providers_fail_clearly_after_authentication():
    await ensure_schema()
    email = f"providers-{uuid.uuid4().hex}@example.com"
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver") as client:
        await register(client, email)
        token = await csrf_token(client)
        refine = await client.post(
            "/api/v1/recognition/refine",
            headers={"X-CSRF-Token": token},
            json={"language": "ISL", "confirmed_labels": ["HELLO"]},
        )
        assert refine.status_code == 503
        assert "configured" in refine.json()["detail"].lower()

        token = await csrf_token(client)
        speech = await client.post(
            "/api/v1/tts/speak",
            headers={"X-CSRF-Token": token},
            json={"text": "Hello."},
        )
        assert speech.status_code == 503
        assert "configured" in speech.json()["detail"].lower()
