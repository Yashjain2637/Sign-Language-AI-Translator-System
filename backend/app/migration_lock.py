"""Transaction-scoped PostgreSQL advisory lock for concurrent schema rollouts."""

from __future__ import annotations

from collections.abc import Callable
from time import monotonic, sleep
from typing import Any, Protocol

from sqlalchemy import text

MIGRATION_LOCK_NAMESPACE = 0x5349474E
MIGRATION_LOCK_ID = 1
MIGRATION_LOCK_WAIT_SECONDS = 30
MIGRATION_LOCK_INTERVAL_SECONDS = 1

_SET_LOCK_TIMEOUT = text("SET LOCAL lock_timeout = '30s'")
_SET_STATEMENT_TIMEOUT = text("SET LOCAL statement_timeout = '120s'")
_LOCK_PARAMETERS = {
    "namespace": MIGRATION_LOCK_NAMESPACE,
    "lock_id": MIGRATION_LOCK_ID,
}
_TRY_TRANSACTION_LOCK = text(
    "SELECT pg_try_advisory_xact_lock(CAST(:namespace AS INTEGER), CAST(:lock_id AS INTEGER))"
)


class MigrationConnection(Protocol):
    def execute(self, statement: Any, parameters: dict[str, int] | None = None) -> Any: ...

    def in_transaction(self) -> bool: ...


def acquire_migration_lock(
    connection: MigrationConnection,
    *,
    timeout_seconds: float = MIGRATION_LOCK_WAIT_SECONDS,
    interval_seconds: float = MIGRATION_LOCK_INTERVAL_SECONDS,
    clock: Callable[[], float] = monotonic,
    wait: Callable[[float], None] = sleep,
) -> None:
    """Acquire a transaction lock; the Alembic transaction releases it on exit."""
    if not connection.in_transaction():
        raise RuntimeError("Migration lock must be acquired inside the Alembic transaction")

    # SET LOCAL is scoped to this migration transaction, including through transaction poolers.
    connection.execute(_SET_LOCK_TIMEOUT)
    connection.execute(_SET_STATEMENT_TIMEOUT)

    deadline = clock() + timeout_seconds
    while True:
        acquired = connection.execute(
            _TRY_TRANSACTION_LOCK, _LOCK_PARAMETERS
        ).scalar_one()
        if acquired:
            return

        remaining = deadline - clock()
        if remaining <= 0:
            raise TimeoutError("Timed out waiting for the PostgreSQL migration lock")
        wait(min(interval_seconds, remaining))
