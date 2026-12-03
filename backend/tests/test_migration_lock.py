import pytest

from app.migration_lock import acquire_migration_lock


class ScalarResult:
    def __init__(self, value):
        self.value = value

    def scalar_one(self):
        return self.value


class FakeConnection:
    def __init__(self, responses, *, active_transaction=True):
        self.responses = list(responses)
        self.calls = []
        self.active_transaction = active_transaction

    def execute(self, statement, parameters=None):
        self.calls.append((str(statement), parameters))
        if "pg_try_advisory_xact_lock" in str(statement):
            return ScalarResult(self.responses.pop(0))
        return ScalarResult(None)

    def in_transaction(self):
        return self.active_transaction


def test_transaction_lock_retries_inside_same_migration_transaction():
    connection = FakeConnection([False, True])
    now = [0.0]
    waits = []

    def clock():
        return now[0]

    def wait(seconds):
        waits.append(seconds)
        now[0] += seconds

    acquire_migration_lock(connection, clock=clock, wait=wait)

    statements = [statement for statement, _ in connection.calls]
    assert any("SET LOCAL lock_timeout" in statement for statement in statements)
    assert any("SET LOCAL statement_timeout" in statement for statement in statements)
    assert sum("pg_try_advisory_xact_lock" in statement for statement in statements) == 2
    assert waits == [1]
    assert connection.active_transaction is True


def test_transaction_lock_retry_budget_is_bounded():
    connection = FakeConnection([False, False, False])
    now = [0.0]
    waits = []

    def clock():
        return now[0]

    def wait(seconds):
        waits.append(seconds)
        now[0] += seconds

    with pytest.raises(TimeoutError, match="migration lock"):
        acquire_migration_lock(
            connection,
            timeout_seconds=2,
            clock=clock,
            wait=wait,
        )

    assert now[0] == 2
    assert waits == [1, 1]
    assert connection.active_transaction is True


def test_transaction_lock_requires_an_open_alembic_transaction():
    connection = FakeConnection([True], active_transaction=False)

    with pytest.raises(RuntimeError, match="inside the Alembic transaction"):
        acquire_migration_lock(connection)

    assert connection.calls == []
