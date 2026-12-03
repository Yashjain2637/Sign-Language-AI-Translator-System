import logging
from time import perf_counter

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import require_csrf
from app.core.db import get_db
from app.models import Preference, User
from app.schemas import SpeakIn
from app.services.cartesia_tts import CartesiaTTS, TTSUnavailable

router = APIRouter(prefix="/tts", tags=["tts"])
service = CartesiaTTS()
logger = logging.getLogger("signai.providers")


@router.post("/speak")
async def speak(
    body: SpeakIn,
    request: Request,
    user: User = Depends(require_csrf),
    db: AsyncSession = Depends(get_db),
) -> Response:
    preference = await db.scalar(
        select(Preference).where(Preference.user_id == user.id)
    )
    if preference and not preference.speech_enabled:
        raise HTTPException(status_code=403, detail="Speech is disabled in Settings")

    voice_id = body.voice_id or (preference.preferred_voice if preference else None)
    speech_language = body.language or (preference.speech_language if preference else None)
    started = perf_counter()
    try:
        audio = await service.speak(body.text, voice_id, speech_language)
    except TTSUnavailable as exc:
        logger.info(
            "provider=tts request_id=%s status=unavailable latency_ms=%.2f",
            getattr(request.state, "request_id", "unknown"),
            (perf_counter() - started) * 1000,
        )
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    latency_ms = (perf_counter() - started) * 1000
    logger.info(
        "provider=tts request_id=%s status=ok latency_ms=%.2f",
        getattr(request.state, "request_id", "unknown"),
        latency_ms,
    )
    return Response(
        content=audio,
        media_type="audio/mpeg",
        headers={
            "Cache-Control": "no-store",
            "X-Processing-Time-Ms": f"{latency_ms:.2f}",
        },
    )
