#!/usr/bin/env python3
"""Create one local test user using explicit environment input; never run in production."""
from __future__ import annotations

import asyncio
import os

from sqlalchemy import select

from app.core.config import get_settings
from app.core.db import SessionLocal
from app.core.security import hash_password, normalize_email
from app.models import Preference, User


async def main() -> int:
    settings = get_settings()
    if settings.app_env not in {"development", "test"}:
        raise SystemExit("Refusing to seed outside APP_ENV=development or APP_ENV=test")
    if SessionLocal is None:
        raise SystemExit("DATABASE_URL is not configured; no test user was created")

    email = normalize_email(os.environ.get("SEED_EMAIL", ""))
    password = os.environ.get("SEED_PASSWORD", "")
    display_name = os.environ.get("SEED_DISPLAY_NAME", "SignAI test user").strip()
    if not email or not password:
        raise SystemExit("Set SEED_EMAIL and SEED_PASSWORD to explicit test-only values")
    if len(password) < 12 or len(password) > 128:
        raise SystemExit("SEED_PASSWORD must be between 12 and 128 characters")

    async with SessionLocal() as session:
        existing = await session.scalar(select(User).where(User.email == email))
        if existing:
            print("Test user already exists; no changes made.")
            return 0

        user = User(
            email=email,
            password_hash=hash_password(password),
            display_name=display_name or None,
        )
        session.add(user)
        await session.flush()
        session.add(Preference(user_id=user.id))
        await session.commit()

    print("Non-production test user created. The password was not displayed or logged.")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
