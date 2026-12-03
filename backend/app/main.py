import asyncio
import logging
import uuid
from contextlib import asynccontextmanager
from collections import deque
from pathlib import Path
from time import monotonic

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse

from app.api.v1.auth import router as auth_router
from app.api.v1.health import router as health_router
from app.api.v1.recognition import router as recognition_router
from app.api.v1.sessions import router as sessions_router
from app.api.v1.settings import router as settings_router
from app.api.v1.tts import router as tts_router
from app.core.config import get_settings
from app.startup import apply_migrations

logger = logging.getLogger("signai.api")
STATIC_ROOT = Path(__file__).parent / "static"


class WindowRateLimiter:
    """Small process-local abuse guard; production replicas need a shared limiter."""

    def __init__(self, max_keys: int = 4096) -> None:
        self.buckets: dict[tuple[str, str], deque[float]] = {}
        self.max_keys = max_keys

    def allow(
        self,
        key: tuple[str, str],
        limit: int,
        window_seconds: float,
        now: float,
    ) -> bool:
        bucket = self.buckets.get(key)
        if bucket is None:
            if len(self.buckets) >= self.max_keys:
                oldest = min(
                    self.buckets,
                    key=lambda item: self.buckets[item][-1]
                    if self.buckets[item]
                    else 0,
                )
                self.buckets.pop(oldest, None)
            bucket = deque()
            self.buckets[key] = bucket

        cutoff = now - window_seconds
        while bucket and bucket[0] <= cutoff:
            bucket.popleft()
        if len(bucket) >= limit:
            return False
        bucket.append(now)
        return True


def create_app() -> FastAPI:
    settings = get_settings()

    @asynccontextmanager
    async def lifespan(application: FastAPI):
        migration_task = None
        if settings.app_env == "production" and settings.database_url:
            application.state.migration_status = "pending"

            async def migrate_in_background() -> None:
                application.state.migration_status = "running"
                try:
                    succeeded = await asyncio.to_thread(
                        apply_migrations,
                        settings.database_url,
                        settings.migration_database_url,
                    )
                except Exception as error:
                    logger.error(
                        "[signai-startup] Migration worker failed (%s).",
                        type(error).__name__,
                    )
                    succeeded = False
                application.state.migration_status = "ready" if succeeded else "failed"

            migration_task = asyncio.create_task(migrate_in_background())
            application.state.migration_task = migration_task

        try:
            yield
        finally:
            if migration_task is not None:
                await migration_task

    app = FastAPI(
        title=settings.app_name,
        version="1.0.0",
        docs_url="/api-docs" if settings.app_env != "production" else None,
        redoc_url=None,
        lifespan=lifespan,
    )
    app.state.migration_status = (
        "pending"
        if settings.app_env == "production" and settings.database_url
        else "unconfigured"
        if settings.app_env == "production"
        else "not_required"
    )
    app.state.migration_task = None
    # Same-origin UI/API traffic needs no CORS; allow cross-origin access only when explicitly configured.
    if settings.frontend_origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=settings.frontend_origins,
            allow_credentials=True,
            allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
            allow_headers=["Content-Type", "X-CSRF-Token"],
        )

    limiter = WindowRateLimiter()
    limits = {
        ("POST", "/api/v1/auth/login"): (10, 60.0),
        ("POST", "/api/v1/auth/register"): (5, 3600.0),
        ("POST", "/api/v1/recognition/refine"): (10, 60.0),
        ("POST", "/api/v1/tts/speak"): (20, 60.0),
    }

    @app.middleware("http")
    async def request_rate_limit(request: Request, call_next):
        rule = limits.get((request.method.upper(), request.url.path))
        if rule:
            limit, window = rule
            client_host = request.client.host if request.client else "unknown"
            action = request.url.path
            if not limiter.allow((client_host, action), limit, window, monotonic()):
                return JSONResponse(
                    status_code=429,
                    content={"detail": "Too many requests. Please wait and try again."},
                    headers={"Retry-After": str(int(window))},
                )
        return await call_next(request)

    @app.middleware("http")
    async def security_headers(request: Request, call_next):
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("Referrer-Policy", "no-referrer")
        response.headers.setdefault("Permissions-Policy", "camera=(self), microphone=()")
        if settings.app_env == "production":
            response.headers.setdefault(
                "Strict-Transport-Security",
                "max-age=31536000; includeSubDomains",
            )
        return response

    @app.middleware("http")
    async def request_context(request: Request, call_next):
        request_id = uuid.uuid4().hex
        request.state.request_id = request_id
        started = monotonic()
        try:
            migration_status = getattr(
                request.app.state, "migration_status", "not_required"
            )
            if (
                request.url.path.startswith("/api/v1/")
                and migration_status not in {"not_required", "ready"}
            ):
                response = JSONResponse(
                    status_code=503,
                    content={"detail": "Database migrations are pending or unavailable."},
                )
            else:
                response = await call_next(request)
        except Exception:
            elapsed_ms = (monotonic() - started) * 1000
            logger.error(
                "request_id=%s method=%s status=500 latency_ms=%.2f",
                request_id,
                request.method,
                elapsed_ms,
            )
            response = JSONResponse(
                status_code=500,
                content={"detail": "Internal server error", "request_id": request_id},
            )
        response.headers["X-Request-ID"] = request_id
        elapsed_ms = (monotonic() - started) * 1000
        logger.info(
            "request_id=%s method=%s status=%s latency_ms=%.2f",
            request_id,
            request.method,
            response.status_code,
            elapsed_ms,
        )
        return response

    app.include_router(health_router)
    app.include_router(auth_router, prefix="/api/v1")
    app.include_router(recognition_router, prefix="/api/v1")
    app.include_router(sessions_router, prefix="/api/v1")
    app.include_router(settings_router, prefix="/api/v1")
    app.include_router(tts_router, prefix="/api/v1")

    static = STATIC_ROOT
    assets = static / "assets"
    models = static / "models"
    if assets.exists() or models.exists():
        from fastapi.staticfiles import StaticFiles

        if assets.exists():
            app.mount("/assets", StaticFiles(directory=assets), name="assets")
        if models.exists():
            app.mount("/models", StaticFiles(directory=models), name="models")

    @app.get("/manus-routes.json", include_in_schema=False)
    async def route_manifest():
        manifest = static / "manus-routes.json"
        if not manifest.is_file():
            raise HTTPException(status_code=404, detail="Route manifest not found")
        return FileResponse(manifest, media_type="application/json")

    @app.get("/{path:path}", include_in_schema=False)
    async def spa(path: str):
        if path.startswith(("api/", "health/")) or path in {
            "api",
            "health",
            "api-docs",
            "openapi.json",
        }:
            raise HTTPException(status_code=404, detail="Not found")
        index = static / "index.html"
        if index.is_file():
            return FileResponse(index)
        raise HTTPException(status_code=404, detail="Not found")

    return app


app = create_app()
