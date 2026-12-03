# SignAI architecture

SignAI uses one production recognition path: browser camera capture → MediaPipe Tasks Vision hand landmarks → application normalization → compact landmark feature WebSocket → FastAPI classifier → prediction stabilization → user-confirmed transcript. Camera frames remain in the browser; they are never uploaded to the recognition server, persisted, or sent to the text-only LLM. The official MediaPipe landmarker supplies hand keypoints but is not the SignAI vocabulary classifier. The classifier artifact must be trained from consented, labeled data.

```mermaid
flowchart LR
    Person[User] -->|explicit camera start| Browser[React + Vite client]
    Browser -->|local frames| Vision[MediaPipe Tasks Vision]
    Vision -->|21 landmarks| Normalize[Normalize 63 values]
    Normalize -->|bounded WebSocket; features only| API[FastAPI API]
    API --> Auth[Argon2id + signed session + CSRF]
    API --> Classifier[scikit-learn classifier + rejection + smoothing]
    API --> DB[(Neon PostgreSQL via SQLAlchemy/Alembic)]
    Classifier -->|candidate + confidence| Browser
    Browser -->|explicit user confirmation/corrections| Transcript[Confirmed transcript]
    Transcript -->|on user action only| Groq[Groq structured refinement]
    Groq -->|validated uncertain proposal| Browser
    Browser -->|user-reviewed text| API
    API --> Cartesia[Cartesia TTS]
    Cartesia -->|temporary audio bytes| Browser
    Browser -->|save only requested session metadata| API
```

## Boundaries

The browser owns camera permission, frame processing, real landmark overlay and the first privacy boundary. The API owns vocabulary validation, model artifact loading, confidence rejection, short-window stabilization, account/session authorization and provider credentials. Groq receives only the confirmed label list and its relevant language/uncertainty metadata. Cartesia receives only the user-reviewed sentence. Audio remains temporary by default. Neon stores users, preferences and session metadata; raw video is not part of the persistence model.

## Development and production serving

During development, the Vite dev server listens on port 3000 and proxies same-origin `/api/v1` requests, `/health/*`, and the recognition WebSocket to FastAPI on loopback port 8000. Production uses the root multi-stage Dockerfile to compile the frontend and copy its static output into the FastAPI image; FastAPI serves the SPA and API on `PORT` (fallback 3000). `/health/live` is the container's unauthenticated liveness target and remains independent of Neon or third-party provider availability. `/health/ready` reports dependency readiness without exposing credentials.

## Known activation boundaries

The repository initially contains no Neon connection string, Groq key, Cartesia key, labeled sign dataset, or SignAI-trained classifier. Until configured, DB-backed auth and persistence, external provider calls and genuine vocabulary classification report unavailable. The MediaPipe hand-landmark model is not a gesture-language model. Any offline evaluation values must come from actual user-collected data; no benchmark is asserted here.
