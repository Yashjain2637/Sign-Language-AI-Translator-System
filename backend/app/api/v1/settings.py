from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import current_auth, require_csrf
from app.core.config import get_settings
from app.core.db import get_db
from app.core.security import clear_auth_cookies
from app.models import Preference, User
from app.schemas import SettingsOut, SettingsPatch

router = APIRouter(prefix="/settings", tags=["settings"])


def settings_output(preference: Preference | None, user: User) -> SettingsOut:
    defaults = get_settings()
    return SettingsOut(
        display_name=user.display_name,
        recognition_language=(
            preference.recognition_language
            if preference
            and preference.recognition_language.upper() == defaults.recognition_language.upper()
            else defaults.recognition_language
        ),
        preferred_voice=preference.preferred_voice if preference else None,
        speech_language=preference.speech_language if preference else None,
        speech_enabled=preference.speech_enabled if preference else True,
        session_history_enabled=preference.session_history_enabled if preference else True,
        theme=preference.theme if preference else "system",
    )


@router.get("", response_model=SettingsOut)
async def get_settings_route(
    user: User = Depends(current_auth),
    db: AsyncSession = Depends(get_db),
) -> SettingsOut:
    preference = await db.scalar(
        select(Preference).where(Preference.user_id == user.id)
    )
    return settings_output(preference, user)


@router.patch("", response_model=SettingsOut)
async def patch_settings(
    body: SettingsPatch,
    user: User = Depends(require_csrf),
    db: AsyncSession = Depends(get_db),
) -> SettingsOut:
    updates = body.model_dump(exclude_unset=True)
    if "display_name" in updates:
        value = updates.pop("display_name")
        user.display_name = value.strip() or None if value is not None else None

    preference_fields = {
        "recognition_language",
        "preferred_voice",
        "speech_language",
        "speech_enabled",
        "session_history_enabled",
        "theme",
    }
    preference_updates = {
        key: value for key, value in updates.items() if key in preference_fields
    }
    requested_language = preference_updates.get("recognition_language")
    configured_language = get_settings().recognition_language.upper()
    if requested_language and requested_language.strip().upper() != configured_language:
        raise HTTPException(
            status_code=422,
            detail=f"Only the configured {configured_language} vocabulary is available.",
        )
    preference = await db.scalar(
        select(Preference).where(Preference.user_id == user.id)
    )
    if preference_updates:
        if preference is None:
            preference = Preference(user_id=user.id)
            db.add(preference)
        for key, value in preference_updates.items():
            setattr(preference, key, value)

    await db.commit()
    if preference is not None:
        await db.refresh(preference)
    await db.refresh(user)
    return settings_output(preference, user)


@router.delete("/account", status_code=204)
async def delete_account(
    response: Response,
    user: User = Depends(require_csrf),
    db: AsyncSession = Depends(get_db),
) -> Response:
    await db.delete(user)
    await db.commit()
    clear_auth_cookies(response)
    response.status_code = 204
    return response
