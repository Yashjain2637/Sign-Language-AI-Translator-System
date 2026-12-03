import asyncio

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import (
    current_auth,
    require_anonymous_csrf,
    require_csrf,
)
from app.core.config import get_settings
from app.core.db import SessionLocal, get_db
from app.core.security import (
    clear_auth_cookies,
    expiry,
    hash_password,
    hash_token,
    new_token,
    normalize_email,
    set_auth_cookies,
    verify_password,
)
from app.models import AuthSession, User
from app.schemas import AuthResponse, LoginIn, RegisterIn, UserOut

router = APIRouter(prefix="/auth", tags=["auth"])


def _csrf_cookie(response: Response, token: str) -> None:
    settings = get_settings()
    response.set_cookie(
        "signai_csrf",
        token,
        max_age=settings.csrf_ttl_hours * 3600,
        secure=settings.cookie_secure,
        httponly=False,
        samesite=settings.cookie_samesite,
        domain=settings.cookie_domain,
        path="/",
    )


@router.get("/csrf")
async def csrf(request: Request, response: Response) -> dict[str, str]:
    """Return an anonymous token or repair a missing/stale session-bound token."""
    token = request.cookies.get("signai_csrf")
    session_token = request.cookies.get("signai_session")
    session_found = False

    if session_token and SessionLocal is not None:
        async with SessionLocal() as db:
            auth = await db.scalar(
                select(AuthSession).where(
                    AuthSession.token_hash == hash_token(session_token)
                )
            )
            if auth:
                session_found = True
                if not token or hash_token(token) != auth.csrf_token_hash:
                    token = new_token()
                    auth.csrf_token_hash = hash_token(token)
                    await db.commit()

    if not token or (session_token and not session_found):
        token = new_token()

    _csrf_cookie(response, token)
    return {"csrf_token": token}


@router.post("/register", response_model=AuthResponse, status_code=201)
async def register(
    body: RegisterIn,
    response: Response,
    db: AsyncSession = Depends(get_db),
    _csrf: str = Depends(require_anonymous_csrf),
) -> dict[str, User]:
    email = normalize_email(str(body.email))
    existing = await db.scalar(select(User).where(User.email == email))
    if existing:
        raise HTTPException(
            status_code=409,
            detail="An account with that email already exists",
        )

    user = User(
        email=email,
        password_hash=await asyncio.to_thread(hash_password, body.password),
        display_name=body.display_name.strip() if body.display_name else None,
    )
    session_token = new_token()
    csrf_token = new_token()
    db.add(user)

    try:
        await db.flush()
        db.add(
            AuthSession(
                user_id=user.id,
                token_hash=hash_token(session_token),
                csrf_token_hash=hash_token(csrf_token),
                expires_at=expiry(get_settings().session_ttl_hours),
            )
        )
        await db.commit()
        await db.refresh(user)
    except IntegrityError as exc:
        await db.rollback()
        raise HTTPException(
            status_code=409,
            detail="An account with that email already exists",
        ) from exc

    set_auth_cookies(response, session_token, csrf_token)
    return {"user": user}


@router.post("/login", response_model=AuthResponse)
async def login(
    body: LoginIn,
    response: Response,
    db: AsyncSession = Depends(get_db),
    _csrf: str = Depends(require_anonymous_csrf),
) -> dict[str, User]:
    user = await db.scalar(
        select(User).where(User.email == normalize_email(str(body.email)))
    )
    password_valid = False
    if user and user.is_active:
        password_valid = await asyncio.to_thread(
            verify_password,
            user.password_hash,
            body.password,
        )
    if not user or not user.is_active or not password_valid:
        raise HTTPException(status_code=401, detail="Invalid email or password")

    session_token = new_token()
    csrf_token = new_token()
    db.add(
        AuthSession(
            user_id=user.id,
            token_hash=hash_token(session_token),
            csrf_token_hash=hash_token(csrf_token),
            expires_at=expiry(get_settings().session_ttl_hours),
        )
    )
    await db.commit()
    set_auth_cookies(response, session_token, csrf_token)
    return {"user": user}


@router.post("/logout", status_code=204)
async def logout(
    request: Request,
    response: Response,
    user: User = Depends(require_csrf),
    db: AsyncSession = Depends(get_db),
) -> Response:
    del user
    await db.delete(request.state.auth_session)
    await db.commit()
    clear_auth_cookies(response)
    response.status_code = 204
    return response


@router.get("/me", response_model=UserOut)
async def me(user: User = Depends(current_auth)) -> User:
    return user
