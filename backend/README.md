# SignAI backend

FastAPI backend for browser-side MediaPipe landmark recognition. Only normalized 63-float vectors cross the recognition WebSocket; camera frames never do. Persistence is external PostgreSQL/Neon only and is disabled when `DATABASE_URL` is absent. In that state the app still starts, liveness is healthy, readiness is false, and auth/data operations return `503` rather than creating fake accounts or records.

## Run

```bash
python3.11 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
alembic upgrade head
uvicorn app.main:app --host 0.0.0.0 --port 3000
```

For plain local HTTP explicitly set `COOKIE_SECURE=false` and `COOKIE_SAMESITE=lax`. Public HTTPS Preview uses `COOKIE_SECURE=true` and `COOKIE_SAMESITE=none`; these values are never inferred from `NODE_ENV` or request scheme. Session cookie is exclusively `signai_session`; CSRF uses `signai_csrf` and/or `X-CSRF-Token`.

The trained sklearn model and sibling label JSON are configured with `RECOGNITION_MODEL_PATH` and `RECOGNITION_LABELS_PATH`; no artifact is bundled. Groq refinement uses strict JSON Schema when configured. Cartesia uses the official `AsyncCartesia` SDK and configurable model/voice; audio is returned ephemerally and not persisted. `GET /health/live` is independent; `GET /health/ready` reports safe dependency statuses and is `503` while DB is unavailable.
