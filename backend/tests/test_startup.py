import pytest

from app import startup


POOLED_NEON_URL = (
    "postgresql://runtime-user:runtime-password@"
    "ep-example-pooler.us-east-2.aws.neon.tech/signai?sslmode=require"
)
DIRECT_NEON_URL = (
    "postgresql://migration-user:migration-password@"
    "ep-example.us-east-2.aws.neon.tech/signai?sslmode=require"
)


def test_migrations_skip_when_database_is_not_configured(monkeypatch, capsys):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("MIGRATION_DATABASE_URL", raising=False)

    def unexpected_upgrade(*args, **kwargs):
        raise AssertionError("Alembic must not run without DATABASE_URL")

    monkeypatch.setattr(startup.command, "upgrade", unexpected_upgrade)

    assert startup.apply_migrations() is True
    assert "skipping migrations" in capsys.readouterr().err


def test_pooled_neon_requires_a_separate_direct_migration_url(monkeypatch, capsys):
    monkeypatch.setenv("DATABASE_URL", POOLED_NEON_URL)
    monkeypatch.delenv("MIGRATION_DATABASE_URL", raising=False)
    monkeypatch.setattr(
        startup.command,
        "upgrade",
        lambda *args, **kwargs: pytest.fail("migration must not use a pooled DSN"),
    )

    assert startup.apply_migrations() is False
    output = capsys.readouterr().err
    assert "MIGRATION_DATABASE_URL is required" in output
    assert POOLED_NEON_URL not in output
    assert "runtime-password" not in output


def test_pooled_migration_url_is_rejected(monkeypatch, capsys):
    monkeypatch.setenv("DATABASE_URL", POOLED_NEON_URL)
    monkeypatch.setenv("MIGRATION_DATABASE_URL", POOLED_NEON_URL)
    monkeypatch.setattr(
        startup.command,
        "upgrade",
        lambda *args, **kwargs: pytest.fail("pooled migration DSN must be rejected"),
    )

    assert startup.apply_migrations() is False
    output = capsys.readouterr().err
    assert "direct, non-pooled Neon endpoint" in output
    assert POOLED_NEON_URL not in output


def test_migrations_upgrade_to_head_with_separate_direct_url(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", POOLED_NEON_URL)
    monkeypatch.setenv("MIGRATION_DATABASE_URL", DIRECT_NEON_URL)
    called = {}

    def fake_upgrade(config, revision):
        called["config"] = config
        called["revision"] = revision

    monkeypatch.setattr(startup.command, "upgrade", fake_upgrade)

    assert startup.apply_migrations() is True
    assert called["revision"] == "head"
    assert called["config"].config_file_name.endswith("backend/alembic.ini")


def test_direct_non_neon_database_url_can_be_used_for_both(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql://fixture:fixture@localhost/signai")
    monkeypatch.delenv("MIGRATION_DATABASE_URL", raising=False)
    called = {}
    monkeypatch.setattr(
        startup.command,
        "upgrade",
        lambda config, revision: called.update(revision=revision),
    )

    assert startup.apply_migrations() is True
    assert called["revision"] == "head"


def test_migration_failure_does_not_log_either_database_url_or_driver_message(
    monkeypatch, capsys
):
    monkeypatch.setenv("DATABASE_URL", POOLED_NEON_URL)
    monkeypatch.setenv("MIGRATION_DATABASE_URL", DIRECT_NEON_URL)

    def fake_upgrade(*args, **kwargs):
        raise RuntimeError(
            f"connection failed: {POOLED_NEON_URL}; migration: {DIRECT_NEON_URL}"
        )

    monkeypatch.setattr(startup.command, "upgrade", fake_upgrade)

    assert startup.apply_migrations() is False
    output = capsys.readouterr().err
    assert "RuntimeError" in output
    assert POOLED_NEON_URL not in output
    assert DIRECT_NEON_URL not in output
    assert "runtime-password" not in output
    assert "migration-password" not in output
    assert "connection failed" not in output
