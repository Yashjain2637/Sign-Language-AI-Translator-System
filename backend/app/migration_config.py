"""Validate and select database URLs for Alembic without exposing their contents."""

from __future__ import annotations

from urllib.parse import SplitResult, parse_qs, urlsplit

_POSTGRES_SCHEMES = {"postgres", "postgresql", "postgresql+psycopg"}
_RUNTIME_POSTGRES_SCHEMES = _POSTGRES_SCHEMES
_TLS_SSLMODES = {"require", "verify-ca", "verify-full"}


class MigrationConfigurationError(ValueError):
    """A safe, value-free description of an invalid migration configuration."""


def _parsed_url(url: str, name: str) -> SplitResult:
    try:
        return urlsplit(url)
    except ValueError as error:
        raise MigrationConfigurationError(f"{name} is not a valid database URL.") from error


def _is_neon_host(hostname: str | None) -> bool:
    return bool(hostname and hostname.lower().rstrip(".").endswith(".neon.tech"))


def _normalized_neon_host(hostname: str) -> str:
    labels = hostname.lower().rstrip(".").split(".")
    if labels[0].endswith("-pooler"):
        labels[0] = labels[0][: -len("-pooler")]
    return ".".join(labels)


def _is_neon_pooled_host(hostname: str | None) -> bool:
    return bool(
        hostname
        and _is_neon_host(hostname)
        and hostname.lower().rstrip(".").split(".")[0].endswith("-pooler")
    )


def is_neon_pooled_url(url: str | None) -> bool:
    if not url:
        return False
    try:
        hostname = urlsplit(url).hostname
    except ValueError:
        return False
    return _is_neon_pooled_host(hostname)


def _requires_tls(url: str, name: str) -> None:
    parsed = _parsed_url(url, name)
    sslmodes = parse_qs(parsed.query, keep_blank_values=True).get("sslmode", [])
    if len(sslmodes) != 1 or sslmodes[0].lower() not in _TLS_SSLMODES:
        raise MigrationConfigurationError(
            f"{name} for Neon must set sslmode=require, verify-ca, or verify-full."
        )


def _neon_target(parsed: SplitResult, name: str) -> tuple[str, int, str]:
    hostname = parsed.hostname
    if not hostname:
        raise MigrationConfigurationError(f"{name} must include a Neon hostname.")
    try:
        port = parsed.port
    except ValueError as error:
        raise MigrationConfigurationError(f"{name} has an invalid port.") from error
    port = 5432 if port is None else port
    if not 1 <= port <= 65535:
        raise MigrationConfigurationError(f"{name} has an invalid port.")
    database = parsed.path.strip("/")
    if not database:
        raise MigrationConfigurationError(f"{name} must include a database name.")
    return _normalized_neon_host(hostname), port, database


def resolve_migration_url(
    database_url: str | None,
    migration_database_url: str | None,
) -> str:
    """Choose a safe Alembic URL and reject pooler, TLS, and target mismatches."""
    if not database_url:
        if migration_database_url:
            raise MigrationConfigurationError(
                "DATABASE_URL is required when MIGRATION_DATABASE_URL is set."
            )
        return ""

    runtime = _parsed_url(database_url, "DATABASE_URL")
    runtime_is_neon = _is_neon_host(runtime.hostname)
    runtime_is_neon_pooled = _is_neon_pooled_host(runtime.hostname)
    runtime_is_postgres = runtime.scheme in _RUNTIME_POSTGRES_SCHEMES

    if runtime_is_neon:
        if not runtime_is_postgres:
            raise MigrationConfigurationError(
                "DATABASE_URL for Neon must use a PostgreSQL URL scheme."
            )
        _requires_tls(database_url, "DATABASE_URL")

    if not migration_database_url:
        if runtime_is_neon_pooled:
            raise MigrationConfigurationError(
                "MIGRATION_DATABASE_URL is required when DATABASE_URL uses Neon's transaction pooler."
            )
        return database_url

    migration = _parsed_url(migration_database_url, "MIGRATION_DATABASE_URL")
    if migration.scheme not in _POSTGRES_SCHEMES or not migration.hostname:
        raise MigrationConfigurationError(
            "MIGRATION_DATABASE_URL must be a valid PostgreSQL URL with a hostname."
        )

    migration_is_neon = _is_neon_host(migration.hostname)
    if _is_neon_pooled_host(migration.hostname):
        raise MigrationConfigurationError(
            "MIGRATION_DATABASE_URL must use a direct, non-pooled Neon endpoint."
        )
    if migration_is_neon and not runtime_is_neon:
        raise MigrationConfigurationError(
            "A Neon MIGRATION_DATABASE_URL requires a matching Neon DATABASE_URL."
        )
    if not runtime_is_postgres:
        raise MigrationConfigurationError(
            "A PostgreSQL MIGRATION_DATABASE_URL requires a PostgreSQL DATABASE_URL."
        )
    if runtime_is_neon and not migration_is_neon:
        raise MigrationConfigurationError(
            "A Neon DATABASE_URL requires a direct Neon MIGRATION_DATABASE_URL."
        )
    if migration_is_neon:
        _requires_tls(migration_database_url, "MIGRATION_DATABASE_URL")
        if _neon_target(runtime, "DATABASE_URL") != _neon_target(
            migration, "MIGRATION_DATABASE_URL"
        ):
            raise MigrationConfigurationError(
                "DATABASE_URL and MIGRATION_DATABASE_URL must target the same Neon endpoint, branch, and database."
            )

    return migration_database_url
