import pytest
from app.core.db import Base, SessionLocal, engine

@pytest.mark.asyncio
async def test_sqlite_schema_can_be_created_when_database_is_configured():
    test_engine = engine
    session_factory = SessionLocal
    if test_engine is None or session_factory is None:
        pytest.skip("DATABASE_URL not configured for this test process")
    assert test_engine is not None and session_factory is not None
    if test_engine.url.get_backend_name() != "sqlite":
        pytest.skip("SQLite compatibility test only")
    async with test_engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    assert {"users", "recognition_sessions", "user_preferences"}.issubset(
        Base.metadata.tables
    )
