import pytest

from app.migration_config import MigrationConfigurationError, resolve_migration_url


POOLED_NEON_URL = (
    "postgresql://runtime-user:fixture@"
    "ep-example-pooler.us-east-2.aws.neon.tech/signai?sslmode=require"
)
DIRECT_NEON_URL = (
    "postgresql://migration-user:fixture@"
    "ep-example.us-east-2.aws.neon.tech/signai?sslmode=require"
)
OTHER_NEON_URL = (
    "postgresql://migration-user:fixture@"
    "ep-another-branch.us-east-2.aws.neon.tech/signai?sslmode=require"
)


def test_neon_runtime_pooler_uses_separate_direct_migration_url():
    assert resolve_migration_url(POOLED_NEON_URL, DIRECT_NEON_URL) == DIRECT_NEON_URL


def test_neon_pooler_is_rejected_without_a_migration_url():
    with pytest.raises(MigrationConfigurationError, match="MIGRATION_DATABASE_URL is required"):
        resolve_migration_url(POOLED_NEON_URL, None)


def test_neon_runtime_rejects_a_non_neon_migration_url():
    with pytest.raises(MigrationConfigurationError, match="direct Neon MIGRATION_DATABASE_URL"):
        resolve_migration_url(
            POOLED_NEON_URL,
            "postgresql://migration:fixture@db.example.com/signai?sslmode=require",
        )


def test_neon_migration_url_rejects_pooler_host():
    with pytest.raises(MigrationConfigurationError, match="direct, non-pooled Neon"):
        resolve_migration_url(POOLED_NEON_URL, POOLED_NEON_URL)


def test_neon_urls_require_explicit_tls():
    with pytest.raises(MigrationConfigurationError, match="DATABASE_URL for Neon must set sslmode"):
        resolve_migration_url(
            "postgresql://runtime:fixture@ep-example-pooler.us-east-2.aws.neon.tech/signai",
            DIRECT_NEON_URL,
        )
    with pytest.raises(MigrationConfigurationError, match="MIGRATION_DATABASE_URL for Neon must set sslmode"):
        resolve_migration_url(
            POOLED_NEON_URL,
            "postgresql://migration:fixture@ep-example.us-east-2.aws.neon.tech/signai",
        )


def test_neon_migration_target_must_match_runtime_branch_and_database():
    with pytest.raises(MigrationConfigurationError, match="same Neon endpoint, branch, and database"):
        resolve_migration_url(POOLED_NEON_URL, OTHER_NEON_URL)

    different_database = DIRECT_NEON_URL.replace("/signai?", "/anotherdb?")
    with pytest.raises(MigrationConfigurationError, match="same Neon endpoint, branch, and database"):
        resolve_migration_url(POOLED_NEON_URL, different_database)


def test_neon_migrations_cannot_be_selected_for_non_neon_runtime_targets():
    with pytest.raises(MigrationConfigurationError, match="matching Neon DATABASE_URL"):
        resolve_migration_url("sqlite+aiosqlite:///:memory:", DIRECT_NEON_URL)
    with pytest.raises(MigrationConfigurationError, match="matching Neon DATABASE_URL"):
        resolve_migration_url(
            "postgresql://fixture:fixture@localhost/signai",
            DIRECT_NEON_URL,
        )


def test_migration_url_requires_a_runtime_database_url():
    with pytest.raises(MigrationConfigurationError, match="DATABASE_URL is required"):
        resolve_migration_url(None, DIRECT_NEON_URL)


def test_direct_neon_and_non_neon_development_urls_are_supported():
    assert resolve_migration_url(DIRECT_NEON_URL, None) == DIRECT_NEON_URL
    assert (
        resolve_migration_url("postgresql://fixture:fixture@localhost/signai", None)
        == "postgresql://fixture:fixture@localhost/signai"
    )
    assert resolve_migration_url("sqlite+aiosqlite:///:memory:", None) == "sqlite+aiosqlite:///:memory:"
