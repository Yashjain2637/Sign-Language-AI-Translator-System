from datetime import timezone

from fastapi import Cookie, Depends, Header, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_db
from app.core.security import constant_time_equal, hash_token, utcnow
from app.models import AuthSession, User


async def current_auth(
    request: Request,
    db: AsyncSession = Depends(get_db),
    signai_session: str | None = Cookie(default=None),
) -> User:
    if not signai_session:
        raise HTTPException(status_code=401, detail="Authentication required")

    auth = await db.scalar(
        select(AuthSession).where(AuthSession.token_hash == hash_token(signai_session))
    )
    if not auth:
        raise HTTPException(status_code=401, detail="Authentication required")

    expires_at = auth.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    if expires_at < utcnow():
        raise HTTPException(status_code=401, detail="Authentication required")

    user = await db.get(User, auth.user_id)
    if not user or not user.is_active:
        raise HTTPException(status_code=401, detail="Authentication required")

    request.state.auth_session = auth
    return user


async def require_anonymous_csrf(
    x_csrf_token: str | None = Header(default=None, alias="X-CSRF-Token"),
    signai_csrf: str | None = Cookie(default=None),
) -> str:
    """Protect login/registration against cross-site form submission."""
    if (
        not x_csrf_token
        or not signai_csrf
        or not constant_time_equal(x_csrf_token, signai_csrf)
    ):
        raise HTTPException(status_code=403, detail="CSRF validation failed")
    return x_csrf_token


async def require_csrf(
    request: Request,
    x_csrf_token: str | None = Header(default=None, alias="X-CSRF-Token"),
    signai_csrf: str | None = Cookie(default=None),
    user: User = Depends(current_auth),
) -> User:
    """Require a same-origin token that also matches the authenticated DB session."""
    auth: AuthSession = request.state.auth_session
    if (
        not x_csrf_token
        or not signai_csrf
        or not constant_time_equal(x_csrf_token, signai_csrf)
        or not constant_time_equal(hash_token(x_csrf_token), auth.csrf_token_hash)
    ):
        raise HTTPException(status_code=403, detail="CSRF validation failed")
    return user
