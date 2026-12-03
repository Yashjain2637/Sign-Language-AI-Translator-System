"""Alembic runtime configuration with Neon-safe transactional migrations."""

from logging.config import fileConfig

from alembic import context
from sqlalchemy import engine_from_config, pool

from app.core.config import get_settings
from app.core.db import metadata
from app.migration_config import resolve_migration_url
from app.migration_lock import acquire_migration_lock
import app.models  # noqa: F401 -- register all tables on shared metadata


config = context.config
if config.config_file_name:
    fileConfig(config.config_file_name)

settings = get_settings()
url = resolve_migration_url(settings.database_url, settings.migration_database_url)
if url.startswith("postgresql://"):
    url = url.replace("postgresql://", "postgresql+psycopg://", 1)
elif url.startswith("postgres://"):
    url = url.replace("postgres://", "postgresql+psycopg://", 1)
if url:
    config.set_main_option("sqlalchemy.url", url.replace("%", "%%"))

target_metadata = metadata


def run_migrations_offline() -> None:
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
        connect_args={"connect_timeout": 10} if "postgresql" in url else {},
    )
    with connectable.connect() as connection:
        is_postgresql = connection.dialect.name == "postgresql"
        context.configure(connection=connection, target_metadata=target_metadata)
        with context.begin_transaction():
            if is_postgresql:
                acquire_migration_lock(connection)
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
