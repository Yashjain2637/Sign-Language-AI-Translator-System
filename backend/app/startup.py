"""Production startup migration runner with value-free diagnostics."""

from __future__ import annotations

import os
import sys
from pathlib import Path

from alembic import command
from alembic.config import Config

from app.migration_config import MigrationConfigurationError, resolve_migration_url


def apply_migrations(
    database_url: str | None = None,
    migration_database_url: str | None = None,
) -> bool:
    database_url = database_url if database_url is not None else os.environ.get("DATABASE_URL")
    migration_database_url = (
        migration_database_url
        if migration_database_url is not None
        else os.environ.get("MIGRATION_DATABASE_URL")
    )
    if not database_url:
        print(
            "[signai-startup] DATABASE_URL is not configured; skipping migrations.",
            file=sys.stderr,
        )
        return True

    try:
        resolve_migration_url(database_url, migration_database_url)
    except MigrationConfigurationError as error:
        print(
            f"[signai-startup] {error} Application startup is not ready.",
            file=sys.stderr,
        )
        return False

    config_path = Path(__file__).resolve().parents[1] / "alembic.ini"
    try:
        command.upgrade(Config(str(config_path)), "head")
    except Exception as error:  # Deliberately avoid logging DSNs or driver exception text.
        print(
            "[signai-startup] Database migration failed "
            f"({type(error).__name__}); application startup is not ready.",
            file=sys.stderr,
        )
        return False

    print("[signai-startup] Database migrations are current.", file=sys.stderr)
    return True


def main() -> int:
    return 0 if apply_migrations() else 1


if __name__ == "__main__":
    raise SystemExit(main())
