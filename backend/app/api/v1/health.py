from fastapi import APIRouter, HTTPException, Request

from app.core.config import get_settings
from app.core.db import database_available
from app.schemas import Availability, ReadyOut
from app.services.cartesia_tts import CartesiaTTS
from app.services.llm import get_refiner
from app.api.v1.recognition import classifier

router = APIRouter(tags=["health"])


@router.get("/health/live")
async def live() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/health/ready", response_model=ReadyOut)
async def ready(request: Request) -> ReadyOut:
    settings = get_settings()
    database_ok = await database_available()
    migration_status = getattr(
        request.app.state, "migration_status", "not_required"
    )
    migration_ok = migration_status in {"not_required", "ready"}
    if migration_status == "unconfigured":
        database_reason = "DATABASE_URL is not configured for production"
    elif migration_status in {"pending", "running"}:
        database_reason = "Database migrations are in progress"
    elif migration_status == "failed":
        database_reason = "Database migrations failed or configuration is invalid"
    elif not database_ok:
        database_reason = "Database is unavailable or not configured"
    else:
        database_reason = None
    recognition_status = classifier.status()
    refiner = get_refiner()
    tts = CartesiaTTS()

    result = ReadyOut(
        ready=database_ok and migration_ok,
        database=Availability(
            configured=bool(settings.database_url),
            available=database_ok,
            reason=database_reason,
        ),
        recognition=Availability(
            configured=bool(settings.recognition_model_path),
            available=recognition_status["available"],
            reason=recognition_status["reason"],
        ),
        llm=Availability(
            configured=refiner.configured,
            available=refiner.configured,
            reason=(
                None
                if refiner.configured
                else f"{settings.llm_provider.title()} provider is not configured"
            ),
        ),
        tts=Availability(
            configured=tts.configured,
            available=tts.configured,
            reason=None if tts.configured else "Cartesia is not configured",
        ),
    )
    if not result.ready:
        raise HTTPException(status_code=503, detail=result.model_dump())
    return result
