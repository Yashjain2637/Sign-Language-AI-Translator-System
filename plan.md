# SignAI — Implementation Plan

## Product and implementation approach

SignAI is a full-stack, limited-vocabulary sign-recognition application, not a universal sign-language translator. It will capture webcam input only after explicit user action, extract hand landmarks, classify only labels from a configured vocabulary, let users confirm/correct labels, conservatively refine that sequence with Groq when configured, and optionally speak user-reviewed text with Cartesia. The interface and documentation will clearly state that isolated static gestures do not convey full sign-language grammar.

The browser is the primary camera and landmark-detection environment: MediaPipe Tasks Vision runs locally and produces 21-point hand landmarks (plus supported handedness/visibility metadata). Only normalized landmark features, never video frames, leave the browser. A FastAPI recognition service will accept bounded landmark messages over a WebSocket or suitable lightweight request path and run the separately packaged scikit-learn classifier, confidence rejection, and prediction smoothing. Raw frame predictions, stable labels, user-confirmed/corrected labels, and generated text remain separate. This keeps image data local, avoids sending video to text-only models, and makes actual model readiness observable. If a model artifact or required labels are unavailable, recognition remains explicitly unavailable; no synthetic predictions, fake confidence, fabricated training metrics, or demo classifier will be presented as live recognition.

The requested backend stack is Python 3.11, FastAPI, Pydantic, SQLAlchemy 2.x, Alembic, and Neon PostgreSQL. Authentication is the explicitly requested application-owned email/password flow (Argon2id hashes, secure application sessions, CSRF defenses where required, and all session queries/mutations scoped to the signed-in user). This project was initialized with server support but without the managed database because that capability is MySQL-compatible and the user explicitly requested external Neon PostgreSQL. Application requests use a protected, production-scoped pooled `DATABASE_URL`; Alembic uses a separate production-scoped, TLS-enabled direct `MIGRATION_DATABASE_URL`, as Neon recommends direct connections for schema migrations. A shared validator enforces direct Neon hosts, explicit TLS, and matching endpoint/branch/database identity for both startup and manual Alembic CLI invocations, and rejects Neon migration URLs paired with non-Neon runtime targets. Production without `DATABASE_URL` remains live for diagnosis but readiness is false and `/api/v1/*` stays gated. Production sessions use a dedicated production-scoped `SECRET_KEY`. FastAPI binds promptly, runs checked-in Alembic migrations in a background worker, keeps liveness responsive, reports readiness false until migrations and the runtime database check succeed, and gates `/api/v1/*` until the migration task completes. The migration lock is PostgreSQL transaction-scoped, bounded by lock-retry and per-statement timeouts, and released by transaction completion. Production schema changes must remain backward-compatible during overlapping rollouts.

The React/Vite/TypeScript/Tailwind frontend will use accessible reusable components, Lucide icons, React Router, and relative `/api/v1` calls. During Preview, Vite listens on the configured port and proxies API/WebSocket traffic to FastAPI; backend requests will not rely on the internal request Host to construct public URLs. Production will use a multi-stage Docker build: compile the Vite application, copy its assets into the Python image, and let FastAPI serve both the SPA and versioned API on the container port (default 3000 or the supplied `PORT`). The container exposes an unauthenticated liveness/readiness path appropriate to its contract. Durable session/user data lives in Neon, never process memory or the container filesystem.

Groq refinement and Cartesia TTS will be isolated behind backend provider services, with provider/model/voice/audio settings loaded only from server environment variables. Current official API docs will be checked before implementing request schemas and identifiers. Missing credentials or unsupported configuration return clear unavailable/error states. No provider call will be described as successful unless actually tested. LLM requests contain only the user-confirmed label sequence and relevant language/uncertainty metadata; the validated structured output is treated as untrusted and never executed. TTS text is length-limited, and raw audio is not persisted by default.

A consent-based data collection and training workflow will capture landmark vectors for chosen labels, keep raw and processed data separate, support varied signers/conditions, split by signer/session where feasible, train a seeded Random Forest or MLP baseline, and save a versioned model and label map. Evaluation scripts will calculate real accuracy, per-class precision/recall, macro F1, confusion matrix, latency, and unknown rejection only from supplied/collected data. The user has supplied production-scoped pooled runtime, direct migration and signing secrets through protected input; no DSN or key is stored in the workspace. Production connection, migration and persistence remain unverified until the new container rollout reports a successful readiness check. Groq/Cartesia credentials, a labeled dataset and trained artifact remain absent, so optional providers and genuine supported-vocabulary prediction remain unavailable. The UI and documentation must report these states honestly.

## Pages and application modules

- `/`: premium landing page with SignAI branding, “Communication, understood.”, recognition explanation, requested CTAs, capture → recognize → refine → speak, honest capability/vocabulary disclosure, privacy/accessibility and documentation/contact/GitHub links. Any UI preview is clearly illustrative and contains no alleged live result.
- `/register`, `/login`: accessible forms, client validation, password visibility/strength, loading and clear safe errors.
- `/app`: protected dashboard with navigation, profile, real session-derived statistics, recent sessions, quick-start, supported-language/model status, and settings entry.
- `/recognize`: live camera workspace, permission/errors, actual landmarks when available, genuine model/confidence state, transcript corrections, sentence refinement/editing, TTS controls and save action.
- `/history`: owner-scoped paginated sessions, date/duration/labels/text, safe audio replay only if a supported private result is stored, and confirmed deletion.
- `/settings`: display name, language, voice/speech preferences, theme/privacy and confirmed account deletion/logout.
- `/status`: safe backend, database, model, LLM and TTS availability; no secret values.

Backend modules separate FastAPI v1 routes, config/security, SQLAlchemy models/session, Pydantic schemas, recognition feature/classifier/smoothing, Groq/Ollama providers, Cartesia service, Alembic migrations, tests and the guarded development seeder. The frontend separates React pages/components, camera/landmark capture, transcript/recognition state, audio controls, authentication context, API client and the public hand-landmarker task asset. `ml/` owns consent-based sample capture, JSONL preparation, normalization, training, label maps, artifacts, evaluation and tests; `docs/` owns architecture, provider compatibility and deployment guidance.

## Security, reliability, and operations

Email/password auth uses normalized email and modern password hashing; application cookies are HttpOnly and secure for HTTPS Preview (`SameSite=None; Secure` for the cross-site HTTPS Preview context, not inferred from `NODE_ENV` or the internal HTTP request). Logout clears the cookie; cross-site state changes are protected appropriately. Never store long-lived auth tokens in localStorage. The production container serves SPA and API from one origin and omits CORS middleware by default; when origins are split, allow only explicitly configured trusted frontend origins. Auth, refinement, and TTS have bounded rate/usage controls. Validate inputs, ownership, vocabulary, session pagination, and TTS length; use secure headers, request IDs, bounded timeouts/retries and sanitized errors/logs. Keep liveness independent of external providers; readiness reports safe dependency status. Camera tracks stop on stop/navigation. Recognition must remain usable without LLM/TTS.

## Project structure

```text
signai/
├── frontend/
│   ├── public/               # Route manifest and browser MediaPipe hand-landmarker task asset
│   └── src/                  # React pages/components, camera recognition, auth context, API client
├── backend/
│   ├── app/                  # FastAPI entrypoint, API v1, core/security/DB, schemas, models, services
│   ├── migrations/           # Alembic environment and schema revisions
│   ├── scripts/              # Explicit non-production development seed utility
│   ├── tests/                # Auth, ownership, API, provider, migration and health tests
│   ├── requirements.txt      # Pinned compatible Python dependencies
│   ├── alembic.ini
│   └── .env.example          # Non-secret backend configuration template
├── ml/
│   ├── signai_ml/            # Landmark normalization, dataset, label-map, model utilities
│   ├── collect.py            # Consent-gated local landmark collection
│   ├── prepare_dataset.py    # Raw JSONL to normalized processed data
│   ├── train.py              # Reproducible baseline classifier training
│   ├── evaluate.py           # Actual-data metrics and unknown rejection
│   ├── tests/                # Normalization and model-contract tests
│   └── data/                 # Empty raw/processed placeholders; user-owned data is not committed
├── docs/                     # Architecture, provider compatibility, deployment, real preview capture
├── frontend/.env.example     # Browser-safe API base only
├── Dockerfile                # Multi-stage production build, FastAPI serves frontend/API
├── docker-compose.yml        # Local dev services without embedded secrets
├── README.md                 # Setup, use, limitations, security, deployment
├── plan.md                   # This approved architecture/design plan
├── TODO.md                   # Outcome criteria and implementation progress
└── app.config.ts             # Project logo metadata
```

## Design system

**Design movement:** Swiss modernist editorial structure translated into a calm professional AI instrument panel.

**Core principles:** Honest status over spectacle; clear separation between observed labels and generated language; deliberate, user-confirmed actions; accessibility and responsive legibility at every size.

**Color philosophy:** White and paper-light surfaces keep the interaction open and readable; near-black anchors primary action and technical precision; layered grays distinguish hierarchy without introducing false emotional signals. Preserve the monochrome palette while using restrained grayscale gradients, dot grids, and tonal texture for depth—no neon or additional hue.

**Layout paradigm:** An editorial split composition on the landing page; a compact left navigation rail and broad, stage-oriented workspace for signed-in use. Reduce unnecessary gutters and blank bands so each page feels fully composed, without removing the spacing needed for reading, focus, or touch. Keep camera, transcript, and generated-language review visually distinct; adapt all surfaces deliberately on mobile.

**Signature elements:** A custom open-corner hand/communication mark; subtle monochrome dot-grid and radial field-guide patterns; camera-frame corner brackets that become a real landmark overlay only when detection is active; separate outlined transcript chips and a solid reviewed-language panel.

**Interaction philosophy:** Permission prompts happen only after an explicit start; each predicted sign requires user confirmation before transcript accumulation; errors state what is unavailable and how to recover. Destructive actions require confirmation, and camera tracks/audio stop visibly on request.

**Animation:** Short, subtle 120–200 ms transitions for navigation, focus, panel opening and status changes; no looping decorative animation; camera/landmark motion reflects actual input only; respect `prefers-reduced-motion` and preserve immediate keyboard interaction.

**Typography system:** Inter (or a close clean sans-serif) for UI and editorial headings; IBM Plex Mono for confidence, model/build state, timestamps, and compact technical metadata. Use a fluid scale with a large landing headline, stronger page/section headings, and comfortably legible body, control-label, and status text; small technical metadata remains secondary but readable.

**Brand essence:** A careful visual bridge from isolated observed hand gestures to user-reviewed speech for people communicating with a limited supported vocabulary. Personality: precise, respectful, calm.

**Brand voice:** Direct, capability-aware, non-patronizing. Example lines: “A sign observed. A sentence reviewed by you.” “Your camera stays yours; only landmark coordinates are sent for recognition.”

**Wordmark & logo:** “SignAI” in a custom wordmark with a paired open-corner palm/speech frame to suggest exchange without claiming universal understanding; monochrome SVG, legible at favicon and sidebar sizes.

**Signature brand color:** Near-black `#111111`, used as the unmistakable action/wordmark color within the requested monochrome system.

## Dependencies and serving decisions

Use pinned Node/package-manager and Python dependencies; review lifecycle-script permissions before installation. Verify current MediaPipe browser task package compatibility, Python/scikit-learn/SQLAlchemy/FastAPI versions, Groq structured-output request format, and Cartesia official SDK/API/model/voice/audio identifiers before coding those integrations. Frontend code contains only public configuration. Use `.env.example` placeholders and protected project secrets for external DSN/provider keys. Preview uses configured port 3000 with Vite proxying relative API and WebSocket routes; production Docker listens on the runtime-provided `PORT` (fallback 3000). The project is server-enabled, external-DB-only, and auto-publish is off; preparing a container contract does not itself publish the application.
