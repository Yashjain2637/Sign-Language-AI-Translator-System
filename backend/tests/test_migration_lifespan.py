import asyncio
import threading

import pytest
from httpx import ASGITransport, AsyncClient
from starlette.testclient import TestClient, WebSocketDenialResponse

from app import main as main_app
from app.api.v1 import health as health_api
from app.core.config import Settings


@pytest.mark.asyncio
async def test_production_liveness_works_while_api_waits_for_migrations(monkeypatch):
    migration_started = threading.Event()
    finish_migration = threading.Event()

    def fake_migration(database_url, migration_database_url):
        migration_started.set()
        finish_migration.wait(timeout=5)
        return True

    async def database_is_available():
        return True

    settings = Settings(
        app_env="production",
        secret_key="s" * 48,
        database_url="postgresql://runtime:fixture@localhost/signai",
        migration_database_url="postgresql://migration:fixture@localhost/signai",
        frontend_origins=[],
    )
    monkeypatch.setattr(main_app, "get_settings", lambda: settings)
    monkeypatch.setattr(main_app, "apply_migrations", fake_migration)
    monkeypatch.setattr(health_api, "get_settings", lambda: settings)
    monkeypatch.setattr(health_api, "database_available", database_is_available)
    application = main_app.create_app()

    async with application.router.lifespan_context(application):
        try:
            assert await asyncio.to_thread(migration_started.wait, 2)
            async with AsyncClient(
                transport=ASGITransport(app=application),
                base_url="http://testserver",
            ) as client:
                live = await client.get("/health/live")
                ready = await client.get("/health/ready")
                api = await client.get("/api/v1/recognition/config")

                assert live.status_code == 200
                assert ready.status_code == 503
                assert (
                    ready.json()["detail"]["database"]["reason"]
                    == "Database migrations are in progress"
                )
                assert api.status_code == 503
                assert "migrations are pending" in api.json()["detail"]

            finish_migration.set()
            await application.state.migration_task
            assert application.state.migration_status == "ready"

            async with AsyncClient(
                transport=ASGITransport(app=application),
                base_url="http://testserver",
            ) as client:
                ready = await client.get("/health/ready")
                api = await client.get("/api/v1/recognition/config")
                assert ready.status_code == 200
                assert api.status_code == 200
        finally:
            finish_migration.set()


@pytest.mark.asyncio
async def test_production_without_database_url_keeps_api_gated(monkeypatch):
    async def database_is_unavailable():
        return False

    def migration_must_not_run(*args, **kwargs):
        pytest.fail("Alembic must not run without DATABASE_URL")

    settings = Settings(
        app_env="production",
        secret_key="s" * 48,
        database_url=None,
        migration_database_url=None,
        frontend_origins=[],
    )
    monkeypatch.setattr(main_app, "get_settings", lambda: settings)
    monkeypatch.setattr(main_app, "apply_migrations", migration_must_not_run)
    monkeypatch.setattr(health_api, "get_settings", lambda: settings)
    monkeypatch.setattr(health_api, "database_available", database_is_unavailable)
    application = main_app.create_app()

    assert application.state.migration_status == "unconfigured"
    async with application.router.lifespan_context(application):
        async with AsyncClient(
            transport=ASGITransport(app=application),
            base_url="http://testserver",
        ) as client:
            live = await client.get("/health/live")
            ready = await client.get("/health/ready")
            api = await client.get("/api/v1/recognition/config")

            assert live.status_code == 200
            assert ready.status_code == 503
            assert (
                ready.json()["detail"]["database"]["reason"]
                == "DATABASE_URL is not configured for production"
            )
            assert api.status_code == 503
            assert "migrations are pending" in api.json()["detail"]


@pytest.mark.parametrize("migration_status", ["pending", "failed", "unconfigured"])
def test_recognition_websocket_upgrade_is_denied_with_http_503(
    monkeypatch, migration_status
):
    settings = Settings(
        app_env="production",
        secret_key="s" * 48,
        database_url=None,
        migration_database_url=None,
        frontend_origins=[],
    )
    monkeypatch.setattr(main_app, "get_settings", lambda: settings)
    application = main_app.create_app()
    application.state.migration_status = migration_status

    with TestClient(application) as client:
        with pytest.raises(WebSocketDenialResponse) as denial:
            with client.websocket_connect("/api/v1/recognition/ws"):
                pytest.fail("WebSocket must not be accepted before migrations complete")

    assert denial.value.status_code == 503
    assert denial.value.json()["detail"] == "Database migrations are pending or unavailable."
