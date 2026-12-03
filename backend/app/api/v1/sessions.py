from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import current_auth, require_csrf
from app.api.v1.recognition import classifier
from app.core.db import get_db
from app.core.config import get_settings
from app.models import Preference, RecognitionSession, User
from app.schemas import SessionCreate, SessionOut, SessionPage

router = APIRouter(tags=["sessions"])


@router.post(
    "/recognition/sessions",
    response_model=SessionOut,
    status_code=201,
)
@router.post(
    "/recognition/save",
    response_model=SessionOut,
    status_code=201,
    include_in_schema=False,
)
async def save_session(
    body: SessionCreate,
    user: User = Depends(require_csrf),
    db: AsyncSession = Depends(get_db),
) -> RecognitionSession:
    preference = await db.scalar(
        select(Preference).where(Preference.user_id == user.id)
    )
    if preference is not None and not preference.session_history_enabled:
        raise HTTPException(
            status_code=403,
            detail="Session history is disabled in Settings; this session was not saved.",
        )

    supported_vocabulary = (
        list(classifier.labels)
        if classifier.available
        else list(get_settings().vocabulary)
    )
    if not supported_vocabulary:
        raise HTTPException(
            status_code=503,
            detail="No supported recognition vocabulary is configured; session saving is unavailable.",
        )

    values = body.model_dump()
    if values["confidences"] and len(values["labels"]) != len(values["confidences"]):
        raise HTTPException(
            status_code=422,
            detail="labels and confidences must have equal lengths",
        )
    submitted_labels = values["labels"] + values["corrections"]
    unsupported = sorted(set(submitted_labels) - set(supported_vocabulary))
    if unsupported:
        raise HTTPException(
            status_code=422,
            detail="Unsupported recognition labels: " + ", ".join(unsupported),
        )
    if not values["confidences"]:
        values["confidences"] = [None] * len(values["labels"])

    session = RecognitionSession(user_id=user.id, **values)
    db.add(session)
    await db.commit()
    await db.refresh(session)
    return session


@router.get("/sessions", response_model=SessionPage)
async def list_sessions(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    user: User = Depends(current_auth),
    db: AsyncSession = Depends(get_db),
) -> dict:
    base = select(RecognitionSession).where(
        RecognitionSession.user_id == user.id
    )
    total = (
        await db.scalar(select(func.count()).select_from(base.subquery())) or 0
    )
    result = await db.execute(
        base.order_by(RecognitionSession.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    items = result.scalars().all()
    return {
        "items": items,
        "page": page,
        "page_size": page_size,
        "total": total,
        "has_next": page * page_size < total,
    }


@router.get("/sessions/{session_id}", response_model=SessionOut)
async def get_session(
    session_id: UUID,
    user: User = Depends(current_auth),
    db: AsyncSession = Depends(get_db),
) -> RecognitionSession:
    session = await db.scalar(
        select(RecognitionSession).where(
            RecognitionSession.id == session_id,
            RecognitionSession.user_id == user.id,
        )
    )
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    return session


@router.delete("/sessions/{session_id}", status_code=204)
async def delete_session(
    session_id: UUID,
    user: User = Depends(require_csrf),
    db: AsyncSession = Depends(get_db),
) -> Response:
    session = await db.scalar(
        select(RecognitionSession).where(
            RecognitionSession.id == session_id,
            RecognitionSession.user_id == user.id,
        )
    )
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    await db.delete(session)
    await db.commit()
    return Response(status_code=204)
