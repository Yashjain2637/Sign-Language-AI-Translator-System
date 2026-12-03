import asyncio
import logging
from datetime import timezone
from time import perf_counter

from fastapi import APIRouter, Depends, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import JSONResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import current_auth, require_csrf
from app.core.config import get_settings
from app.core.db import get_db
from app.core.security import constant_time_equal, hash_token, utcnow
from app.models import AuthSession, User
from app.schemas import RecognitionConfig, RecognitionStatus, RefineIn, RefineOut
from app.services.groq_provider import RefinementUnavailable
from app.services.llm import get_refiner
from app.services.recognition import (
    FeatureValidationError,
    RecognitionClassifier,
    VoteSmoother,
    normalize_landmarks,
    validate_features,
)

router = APIRouter(prefix="/recognition", tags=["recognition"])
classifier = RecognitionClassifier()
logger = logging.getLogger("signai.providers")


@router.get("/config", response_model=RecognitionConfig)
async def config() -> RecognitionConfig:
    settings = get_settings()
    status = classifier.status()
    return RecognitionConfig(
        language=settings.recognition_language,
        vocabulary=status["vocabulary"],
        confidence_threshold=classifier.effective_threshold,
        feature_dimensions=129,
        architecture="browser_mediapipe_landmarks",
        model_available=status["available"],
        detail=status["reason"],
    )


@router.get("/status", response_model=RecognitionStatus)
async def status() -> dict:
    return classifier.status()


@router.post("/refine", response_model=RefineOut)
async def refine(
    body: RefineIn,
    request: Request,
    user: User = Depends(require_csrf),
) -> dict:
    del user
    vocabulary = classifier.labels if classifier.available else get_settings().vocabulary
    if not vocabulary:
        raise HTTPException(
            status_code=503,
            detail="No supported recognition vocabulary is configured.",
        )
    if any(
        label not in vocabulary
        for label in body.confirmed_labels + body.corrections
    ):
        raise HTTPException(
            status_code=422,
            detail="One or more labels are outside the configured vocabulary",
        )

    provider = get_refiner()
    started = perf_counter()
    try:
        result = await provider.refine(
            body.confirmed_labels,
            body.language,
            body.uncertainties,
            body.corrections,
        )
    except RefinementUnavailable as exc:
        logger.info(
            "provider=llm provider_name=%s request_id=%s status=unavailable latency_ms=%.2f",
            get_settings().llm_provider,
            getattr(request.state, "request_id", "unknown"),
            (perf_counter() - started) * 1000,
        )
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    latency_ms = (perf_counter() - started) * 1000
    logger.info(
        "provider=llm provider_name=%s request_id=%s status=ok latency_ms=%.2f",
        get_settings().llm_provider,
        getattr(request.state, "request_id", "unknown"),
        latency_ms,
    )
    return {
        "original_labels": body.confirmed_labels,
        **result.model_dump(),
        "latency_ms": latency_ms,
    }


@router.websocket("/ws")
async def websocket(websocket: WebSocket) -> None:
    migration_status = getattr(
        websocket.app.state, "migration_status", "not_required"
    )
    if migration_status not in {"not_required", "ready"}:
        await websocket.send_denial_response(
            JSONResponse(
                status_code=503,
                content={"detail": "Database migrations are pending or unavailable."},
            )
        )
        return
    await websocket.accept()
    try:
        session_token = websocket.cookies.get("signai_session")
        csrf_cookie = websocket.cookies.get("signai_csrf")
        origin = websocket.headers.get("origin")
        allowed_origins = get_settings().frontend_origins
        if allowed_origins and origin not in allowed_origins:
            await websocket.send_json({"error": "Origin is not allowed"})
            await websocket.close(code=1008)
            return
        if not session_token or not csrf_cookie:
            await websocket.send_json({"error": "Authentication required"})
            await websocket.close(code=1008)
            return

        from app.core.db import SessionLocal

        if SessionLocal is None:
            await websocket.send_json({"error": "Database is not configured"})
            await websocket.close(code=1013)
            return

        try:
            auth_message = await asyncio.wait_for(websocket.receive_json(), timeout=10)
        except (asyncio.TimeoutError, ValueError):
            await websocket.send_json({"error": "WebSocket authentication timed out"})
            await websocket.close(code=1008)
            return
        csrf_token = (
            auth_message.get("csrf")
            if isinstance(auth_message, dict)
            and auth_message.get("type") == "auth"
            else None
        )
        if (
            not csrf_token
            or not constant_time_equal(csrf_token, csrf_cookie)
        ):
            await websocket.send_json({"error": "Authentication or CSRF validation failed"})
            await websocket.close(code=1008)
            return

        async with SessionLocal() as db:
            auth = await db.scalar(
                select(AuthSession).where(
                    AuthSession.token_hash == hash_token(session_token)
                )
            )
            if not auth:
                await websocket.send_json({"error": "Authentication required"})
                await websocket.close(code=1008)
                return
            expires_at = auth.expires_at
            if expires_at.tzinfo is None:
                expires_at = expires_at.replace(tzinfo=timezone.utc)
            user = await db.get(User, auth.user_id)
            if (
                expires_at < utcnow()
                or not user
                or not user.is_active
                or not constant_time_equal(hash_token(csrf_token), auth.csrf_token_hash)
            ):
                await websocket.send_json({"error": "Authentication or CSRF validation failed"})
                await websocket.close(code=1008)
                return

        await websocket.send_json({"type": "ready"})
        stable_count = get_settings().stable_frame_count
        smoother = VoteSmoother(
            window_size=max(5, stable_count + 2),
            stable_count=stable_count,
        )
        while True:
            try:
                message = await websocket.receive_json()
            except ValueError:
                await websocket.send_json({"error": "invalid_json"})
                continue
            if not isinstance(message, dict):
                await websocket.send_json({"error": "message_must_be_an_object"})
                continue

            if message.get("type") == "no_hand":
                smoother.reset()
                await websocket.send_json(
                    {
                        "label": None,
                        "confidence": None,
                        "status": "unknown",
                        "stable": False,
                        "stable_label": None,
                        "stable_confidence": None,
                    }
                )
                continue

            try:
                if "features" in message:
                    features = validate_features(message["features"])
                elif "landmarks" in message:
                    features = normalize_landmarks(message["landmarks"])
                else:
                    await websocket.send_json({"error": "expected_features_or_landmarks"})
                    continue
            except FeatureValidationError:
                await websocket.send_json({"error": "invalid_features"})
                continue

            try:
                inference_started = perf_counter()
                candidate = classifier.predict(features)
                inference_latency_ms = (perf_counter() - inference_started) * 1000
            except RuntimeError:
                await websocket.send_json(
                    {
                        "label": None,
                        "confidence": None,
                        "status": "unavailable",
                        "stable": False,
                        "stable_label": None,
                        "stable_confidence": None,
                    }
                )
                continue

            stable = smoother.update(
                candidate["label"], candidate["confidence"]
            )
            await websocket.send_json(
                {
                    **candidate,
                    "stable": stable is not None,
                    "stable_label": stable["label"] if stable else None,
                    "stable_confidence": stable["confidence"] if stable else None,
                    "recognition_latency_ms": inference_latency_ms,
                }
            )
    except WebSocketDisconnect:
        return