from datetime import datetime, timezone
from types import SimpleNamespace
from typing import cast

import pytest
from fastapi import HTTPException
from httpx import ASGITransport, AsyncClient
from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

import app.main as main_app
from app.api.v1 import sessions as sessions_api
from app.core.config import Settings
from app.models import User
from app.schemas import SessionCreate


def test_session_timestamps_reject_naive_and_normalize_aware_non_utc():
    with pytest.raises(ValidationError, match="timezone"):
        SessionCreate(language="ISL", started_at=datetime(2026, 1, 1, 12, 0, 0))

    body = SessionCreate.model_validate(
        {
            "language": "ISL",
            "started_at": "2026-01-01T12:00:00+02:00",
            "completed_at": "2026-01-01T10:00:08Z",
        }
    )
    assert body.started_at == datetime(2026, 1, 1, 10, 0, tzinfo=timezone.utc)
    assert body.completed_at == datetime(2026, 1, 1, 10, 0, 8, tzinfo=timezone.utc)


def test_session_labels_are_normalized_before_vocabulary_check():
    body = SessionCreate(
        language="ISL",
        labels=[" TEST_HELLO "],
        corrections=["TEST_GOODBYE"],
    )
    assert body.labels == ["TEST_HELLO"]


@pytest.mark.asyncio
async def test_session_save_rejects_missing_or_unsupported_vocabulary(monkeypatch):
    class FakeDB:
        async def scalar(self, statement):
            return None

    user = SimpleNamespace(id="test-user")
    typed_user = cast(User, user)
    database = cast(AsyncSession, FakeDB())
    monkeypatch.setattr(sessions_api.get_settings(), "vocabulary", [])
    with pytest.raises(HTTPException) as missing:
        await sessions_api.save_session(
            SessionCreate(language="ISL", labels=["TEST_HELLO"]), typed_user, database
        )
    assert missing.value.status_code == 503

    monkeypatch.setattr(sessions_api.get_settings(), "vocabulary", ["TEST_HELLO"])
    with pytest.raises(HTTPException) as unsupported:
        await sessions_api.save_session(
            SessionCreate(language="ISL", labels=["NOT_SUPPORTED"]), typed_user, database
        )
    assert unsupported.value.status_code == 422


def test_production_same_origin_configuration_allows_empty_cors_origins():
    settings = Settings(
        app_env="production",
        secret_key="s" * 48,
        database_url=None,
        frontend_origins=[],
    )
    assert settings.frontend_origins == []


@pytest.mark.asyncio
async def test_same_origin_production_does_not_grant_cross_origin_cors(monkeypatch):
    settings = Settings(
        app_env="production",
        secret_key="s" * 48,
        database_url=None,
        frontend_origins=[],
    )
    monkeypatch.setattr(main_app, "get_settings", lambda: settings)
    application = main_app.create_app()

    async with AsyncClient(
        transport=ASGITransport(app=application),
        base_url="https://signai.example",
    ) as client:
        response = await client.get(
            "/health/live",
            headers={"Origin": "https://untrusted.example"},
        )

    assert response.status_code == 200
    assert "access-control-allow-origin" not in response.headers


@pytest.mark.asyncio
async def test_public_landmarker_model_is_served_as_a_file_not_spa_html(
    monkeypatch, tmp_path
):
    model_dir = tmp_path / "models"
    model_dir.mkdir()
    model_path = model_dir / "hand_landmarker.task"
    model_path.write_bytes(b"test-model-bytes")
    (tmp_path / "index.html").write_text("<html>spa fallback</html>")

    settings = Settings(
        app_env="production",
        secret_key="s" * 48,
        database_url=None,
        frontend_origins=[],
    )
    monkeypatch.setattr(main_app, "get_settings", lambda: settings)
    monkeypatch.setattr(main_app, "STATIC_ROOT", tmp_path)
    application = main_app.create_app()

    async with AsyncClient(
        transport=ASGITransport(app=application),
        base_url="https://signai.example",
    ) as client:
        response = await client.get("/models/hand_landmarker.task")

    assert response.status_code == 200
    assert response.content == b"test-model-bytes"
    assert "text/html" not in response.headers.get("content-type", "")
