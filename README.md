# SignAI

**Bridging communication through intelligent vision.**

SignAI is a full-stack, limited-vocabulary sign-recognition workspace. It captures camera frames only after the user explicitly starts the camera, detects hand landmarks locally in the browser, sends compact normalized landmark features (not video) to a configured classifier, and requires the user to confirm or correct a stable sign before it enters a transcript. Optional providers can propose cautious text from that confirmed sequence and speak text the user has reviewed.

> **Current activation state:** the repository contains the application, migration, tests, and consent-based data/training workflow, but no Neon connection string, labeled sign dataset, SignAI-trained classifier, Groq key, Cartesia key, or configured public contact/GitHub destination. The UI reports these missing dependencies instead of inventing predictions, provider success, metrics, or account data. DB-backed signup/login and persistence become active after a valid Neon database is configured and migrated; genuine vocabulary predictions require a separately trained artifact.

## Preview

This is a real browser capture of the SignAI landing page. The illustrated interface is explicitly labeled as a preview; it does not show a fabricated camera stream, sign prediction, or confidence score.

![SignAI landing-page preview; illustrative workspace is disclosed and no live prediction is shown](docs/signai-preview.webp)

The footer's contact email and project-repository URL are optional deployment settings (`VITE_CONTACT_EMAIL` and `VITE_GITHUB_URL`). Neither was supplied for this project, so no external destination is fabricated.

## Features and boundaries

- Responsive React/Vite application with public landing/documentation pages; register/login; protected dashboard, live recognition, history, settings, and system-status routes.
- Browser-side MediaPipe Tasks Vision hand detection. The checked-in `hand_landmarker.task` is a hand-landmark asset—not a SignAI sign-language classifier.
- A FastAPI WebSocket classifier interface with 63-value normalized landmark vectors, confidence rejection, temporal smoothing, duplicate suppression, and stable candidate confirmation. No trained classifier or vocabulary labels are bundled.
- Consent-gated local landmark collection, JSONL dataset validation/preparation, deterministic Random Forest training, label-map/model artifacts, and evaluation using actual input data.
- Argon2id password hashing, server-managed application sessions, CSRF checks, protected routes, user-owned session history, per-user settings, and an explicit history opt-out.
- Optional structured conservative refinement through Groq or a separately configured local Ollama service, plus optional Cartesia speech from reviewed text. Provider keys and model/voice settings stay on the server.
- Independent liveness and dependency readiness routes. The UI shows which service is actually configured without revealing secret values.

SignAI recognizes only labels represented by a model trained for a specific vocabulary and configuration. An isolated static gesture is not full sign-language grammar or sentence-level translation. Continuous/dynamic sign recognition is not implemented. The in-app `/docs` route provides product documentation when the app is running; more implementation details are in [the architecture note](docs/architecture.md).

## Architecture

```mermaid
flowchart LR
  User -->|explicit start| Browser[React + Vite]
  Browser -->|camera frames stay local| MP[MediaPipe Tasks Vision]
  MP -->|21 hand landmarks| Normalize[Normalize to 63 values]
  Normalize -->|features only| API[FastAPI /api/v1]
  API --> Model[scikit-learn classifier, rejection, smoothing]
  Model -->|candidate + confidence| Browser
  Browser -->|user confirmation/correction| Transcript[Confirmed signs]
  Transcript -->|explicit request only| LLM[Groq or optional Ollama]
  LLM -->|validated proposal| Browser
  Browser -->|user-reviewed sentence| TTS[Cartesia service]
  TTS -->|temporary audio| Browser
  API --> DB[(Neon PostgreSQL)]
```

The browser owns camera permission and frame/landmark processing; raw frames are never uploaded, persisted, or sent to the text-only LLM. The FastAPI service owns the classifier artifact, account/session authorization, vocabulary validation, providers, and persistence. Neon is external and is accessed only through the server-side `DATABASE_URL`. See [the provider compatibility notes](docs/provider-compatibility.md) for the currently documented Groq, Ollama, MediaPipe, and Cartesia request details.

## Stack and repository map

- **Frontend:** React, Vite, TypeScript, Tailwind CSS, React Router, Lucide, browser MediaPipe Tasks Vision, Vitest.
- **Backend:** Python 3.11, FastAPI, Pydantic, SQLAlchemy 2.x, Alembic, async psycopg, Argon2id, pytest.
- **Persistence:** external Neon PostgreSQL (not the platform-managed MySQL database).
- **ML workflow:** NumPy and scikit-learn; OpenCV/MediaPipe Python packages are scoped to local collection/training work.
- **Serving:** a multistage Dockerfile builds the frontend and serves the SPA/API through FastAPI on `${PORT:-3000}`.

```text
frontend/
  public/manus-routes.json       Static declaration of every page route
  public/models/hand_landmarker.task
  src/components/                Layout, accessible UI, toast viewport and error boundary
  src/context/                   Authentication state
  src/lib/                       API contracts, CSRF and feature helpers
  src/pages/                     Landing, docs, auth, dashboard, recognize, history, settings, status
backend/
  app/main.py                    FastAPI middleware, API registration and SPA serving
  app/api/v1/                    Auth, recognition, session, settings, TTS and health routes
  app/core/                      Configuration, security, database/session factory
  app/services/                  Classifier, Groq/Ollama and Cartesia adapters
  migrations/                    Alembic environment and schema
  scripts/                       Non-production-only seed utility
  tests/                         Isolated auth/API/provider/health tests
ml/
  signai_ml/                     Feature normalization, dataset, label-map and model utilities
  collect.py                     Consent-gated local landmark collection
  prepare_dataset.py             Raw JSONL to processed training data
  train.py / evaluate.py         Baseline training and actual-data evaluation
  data/raw/                      Empty in repository; user-collected consented JSONL only
  data/processed/                Empty in repository; generated processed dataset only
docs/
  architecture.md
  provider-compatibility.md
  deployment.md
  signai-preview.webp            Actual landing-page browser capture
```

## Requirements and local setup

Use Node.js 22 (the tested project pin is in `.nvmrc`), pnpm 11.25.0 (pinned through `packageManager`), and Python 3.11. Python's version must be available before creating the virtual environment. For example, `uv python install 3.11` installs an isolated Python interpreter; otherwise install Python 3.11 through your normal package manager.

```bash
# From the repository root
corepack enable
corepack prepare pnpm@11.25.0 --activate
python3.11 -m venv .venv
. .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r backend/requirements.txt
pnpm install --frozen-lockfile

# Optional local landmark-data collection/training dependencies
python -m pip install -r ml/requirements-optional.txt

# Create ignored local configuration files; replace placeholders locally only
cp backend/.env.example backend/.env
cp frontend/.env.example frontend/.env
```

Set a unique development signing secret and a real **development** Neon connection string in `backend/.env` before using account, persistence, or migration features. The shown Neon host, credentials, email, and URLs are placeholders only. Configure an isolated Neon development project/branch, SSL, and an appropriate pooled connection; the project does not silently substitute SQLite for application runtime data. `DATABASE_URL` is the application runtime target. `pnpm migrate` writes schema changes to the database named by `MIGRATION_DATABASE_URL` when that value is set, otherwise to the direct runtime database in `DATABASE_URL`; it does not modify either URL. Inspect that target before running it. For Neon, the direct migration URL must match the pooled runtime endpoint/branch and database (the host is the same after removing `-pooler`). The automated tests use isolated in-memory SQLite and never use Neon.

`frontend/.env` may contain only browser-safe values. `VITE_CONTACT_EMAIL` and `VITE_GITHUB_URL` can be set when those public destinations exist. Do not put database credentials, provider keys, session secrets, or other private values in frontend variables.

### Run the app

```bash
# HTTPS-hosted/embedded Preview: SameSite=None; Secure is explicit
pnpm dev

# Plain-HTTP localhost: separate, explicitly insecure local cookie configuration
pnpm dev:local
```

FastAPI listens on loopback port 8000. Vite listens on port 3000 and proxies `/api/*`, `/health/*`, and the recognition WebSocket to FastAPI. The application must be opened through HTTPS for a real camera in a non-localhost deployment. Do not infer production cookie settings from the development server's internal request scheme.

Useful commands:

```bash
pnpm test       # Vitest, then backend + ML pytest with isolated in-memory SQLite
pnpm build      # TypeScript project build and Vite production bundle
pnpm migrate    # Writes schema to the database referenced by MIGRATION_DATABASE_URL, else direct DATABASE_URL
```

The FastAPI OpenAPI endpoint is available at `/api-docs` in non-production development. The React `/docs` page is product documentation; production disables FastAPI's interactive schema routes by default.

## Database, authentication and privacy

SQLAlchemy 2.x models and the initial Alembic revision define UUID users, owner-scoped recognition sessions, and per-user preferences (including recognition language, voice/speech language, theme, speech enablement, and session-history preference). Configure `DATABASE_URL` with the TLS-enabled pooled Neon PostgreSQL DSN for application traffic. Configure `MIGRATION_DATABASE_URL` with a separate TLS-enabled direct Neon DSN, without `-pooler`, for Alembic; it must match the runtime endpoint/branch and database. Shared URL validation is applied to both production startup and every Alembic invocation, so manual `pnpm migrate` cannot silently target another Neon branch/database, use a pooled Neon URL, or omit TLS. Neon documents that its pooled host uses PgBouncer transaction mode and recommends direct connections for schema migrations ([pooling](https://neon.com/docs/connect/connection-pooling), [migration workflow](https://neon.com/docs/guides/liquibase-workflow)). Both values are server-only and never exposed to the browser.

Registration/login use normalized email and Argon2id password hashes. Session and CSRF state use server-managed cookies; HTTPS Preview uses `SameSite=None; Secure`. State-changing requests require the CSRF header/cookie checks. Authenticated history reads, saves, and deletions are scoped to the current user. Users may disable saving new session history; this does not expose, erase, or permit access to another user's data. Account deletion requires explicit confirmation.

Camera access begins only after Start. MediaPipe runs in the browser and the websocket accepts normalized landmarks, not images. Video and raw audio are not stored. Speech audio is returned temporarily and object URLs are revoked; provider data handling remains subject to each provider's current terms. Review those terms before enabling an external integration with real user content.

The development seed utility refuses production mode and has no embedded/default user credentials. Do not run destructive migrations or seed commands against a database with user records without review. For tests, use the provided root command, which points at isolated in-memory SQLite rather than the shared Neon target.

## Collect data and train a real vocabulary model

No user dataset, learned model, or benchmark is included. The browser/CLI collection workflow requires informed consent, selected label, signer/session/dataset IDs, capture variation, and metadata; it stores landmark coordinates only, not frames or video. Keep collected and processed datasets private and out of Git.

The repository includes Google's browser hand-landmarker task at `frontend/public/models/hand_landmarker.task`. The separate Python collector accepts that local file as its `--model-asset`; it is not a trained SignAI vocabulary model.

```bash
cd ml
python collect.py --label hello --signer-id signer-01 --session-id s01 \
  --dataset-id signai-v1 --variation "front, neutral lighting" \
  --model-asset ../frontend/public/models/hand_landmarker.task \
  --output data/raw/signer-01_s01.jsonl --min-samples 40

python prepare_dataset.py data/raw/signer-01_s01.jsonl \
  --output data/processed/dataset.npz --label-map label_map.json
python train.py --data data/processed/dataset.npz --label-map label_map.json \
  --output model.joblib --seed 20241001 --trees 300 --unknown-threshold 0.75
python evaluate.py --data data/processed/dataset.npz --model model.joblib
```

The `backend/.env.example` sets an explicit confidence-threshold override of 0.75; train and evaluate at that same value unless you deliberately select another runtime override. The artifact's threshold is otherwise the default and its effective value is shown by recognition configuration.

Gather multiple consented samples per label across different people and capture conditions, preferably with multiple signer/session groups. Inspect the split method, per-class errors, macro F1, confusion matrix, latency and rejection behavior before use. Evaluation prints only measurements computed from actual supplied data; rejection rate is not open-set unknown accuracy. Keep the private artifact outside Git, configure `RECOGNITION_MODEL_PATH` and the actual label mapping/vocabulary, then check `/api/v1/recognition/status` and `/health/ready`. If no suitable artifact is configured, the workspace returns an unavailable/unknown state rather than a synthetic prediction.

The full record schema, validation behavior and command details are in [`ml/README.md`](ml/README.md).

## API and integrations

Versioned application APIs use `/api/v1`:

| Area | Routes |
| --- | --- |
| Auth | `POST /auth/register`, `/auth/login`, `/auth/logout`; `GET /auth/me`, `/auth/csrf` |
| Recognition | `GET /recognition/config`, `/recognition/status`; `WS /recognition/ws`; `POST /recognition/refine`, `/recognition/sessions` |
| Sessions | Paginated `GET /sessions`; `GET` and `DELETE /sessions/{session_id}` |
| Settings | `GET/PATCH /settings`; `DELETE /settings/account` after explicit confirmation |
| Speech | `POST /tts/speak` |
| Health (root paths) | `GET /health/live`, `/health/ready` |

The websocket's inference messages carry one hand's normalized 63-float feature vector. No per-frame call is made to an LLM or TTS provider. Liveness remains independent of providers; readiness reports dependency state without secrets and returns unavailable until required dependencies are ready. The status page distinguishes backend, database, model, LLM and TTS.

**Groq** is optional and receives only user-confirmed labels and relevant language/uncertainty metadata, only after the user explicitly requests refinement. A Pydantic schema validates the proposal; it is editable and is never executed. The optional **Ollama** adapter is intended for an operator-configured local/self-hosted endpoint. **Cartesia** receives only user-reviewed text; model, voice, language, and output format are configured server-side/per-user and API credentials are not exposed to React. A TTS language code does not guarantee that a selected voice supports the requested locale/accent. No real provider request has been performed for this repository because provider credentials were not supplied. Missing configuration is surfaced as an error/unavailable status; recognition remains independent.

See [`docs/provider-compatibility.md`](docs/provider-compatibility.md) for verified official request contracts and links.

## Tests, migration and deployment

```bash
pnpm test
pnpm build

# For Neon, confirm DATABASE_URL is the intended runtime branch and MIGRATION_DATABASE_URL is
# its direct, non-pooled endpoint before applying schema changes:
pnpm migrate
```

The backend/ML suite uses isolated SQLite in tests; it does not write to Neon. Tests cover auth/CSRF, ownership/session flows, vocabulary/timezone/threshold validation, provider failure handling, status, feature normalization, unknown rejection, smoothing, shared startup/CLI URL validation, pooler/TLS and target-mismatch rejection, missing-DB fail-closed behavior, pre-accept WebSocket 503 denial, background migration readiness, transaction-lock timeouts, and secret-safe failures. Frontend tests cover feature helpers, auth state, profile-menu interaction, websocket protocol, actual sample-export metadata, stable-candidate retention, readiness-state mapping, and accessible toast feedback. The latest verified run passed 20 frontend tests and 54 backend/ML tests; `pnpm build` passed TypeScript and Vite production compilation, Pyright reported zero issues, and offline Alembic SQL generation, CLI rejection checks, and `git diff --check` passed. Pytest reported one non-failing Starlette TestClient/httpx deprecation warning. These checks do not replace testing with a real camera, dataset, Neon account, Groq key, or Cartesia credentials.

The multistage `Dockerfile` installs the pinned workspace and backend dependencies, compiles the Vite app, copies its static output into FastAPI's static root, runs as a non-root user, and listens on `0.0.0.0:${PORT:-3000}`. It does not need private secrets at image-build time. The platform assigns the published site URL; a custom domain is optional. The container serves UI and API on the same origin, so CORS is disabled by default and `FRONTEND_ORIGINS=[]` is safe. If frontend and API are later split across origins, allow only the exact trusted HTTPS frontend origin(s). FastAPI binds before the production migration task runs in a background worker; `/health/live` remains responsive, `/health/ready` returns 503 until migrations and the runtime database check succeed, and HTTP API requests plus the recognition WebSocket handshake are denied with HTTP 503 before reaching the database-dependent handlers. Missing production `DATABASE_URL` also keeps readiness false and API traffic gated. The deploy health path is `/health/ready`. Alembic uses the direct `MIGRATION_DATABASE_URL`; application traffic uses pooled `DATABASE_URL`. The transaction-scoped advisory lock has a 30-second retry budget, a 30-second lock timeout, and a 120-second timeout per SQL statement; these do not impose a fixed total migration duration. Failed migration/configuration keeps readiness false and blocks API traffic without logging connection details. Keep automatic revisions additive and backward-compatible. The filesystem/container is ephemeral, so all durable state belongs in Neon or a separately configured private object store.

A deployment declaration is recorded in the Manus project configuration. SignAI is published at [https://signai-dkm54ujf.manus.space](https://signai-dkm54ujf.manus.space) from checkpoint `9c0db46dfb8209959f7a3ebbd67f7dafdeaf8927`; Manus assigned the HTTPS origin, so no custom domain was needed. Production-scoped pooled `DATABASE_URL`, direct `MIGRATION_DATABASE_URL`, and session-signing secrets are configured; their operational validity and schema migration remain to be confirmed after the new rollout at `/health/ready`. Genuine sign recognition still needs consented data and a trained artifact, while Groq/Cartesia need valid provider configuration. See [`docs/deployment.md`](docs/deployment.md) for setup, prerequisites, checks, and troubleshooting.

## Troubleshooting

- **Signup/login or history reports database unavailable:** configure a valid development Neon pooled `DATABASE_URL` and a separate direct `MIGRATION_DATABASE_URL`, then apply Alembic migrations only to that development branch. Do not copy production user data into tests.
- **The app shows “No trained model available”:** this is expected with the repository as provided. Collect consented examples, prepare the dataset, train/evaluate a model, and configure the artifact and real vocabulary labels. The MediaPipe hand-landmarker file is not a sign classifier.
- **Camera unavailable/denied:** use HTTPS or localhost, explicitly permit camera access, and check that another app/browser tab is not holding the device.
- **Refinement or speech unavailable:** configure the chosen Groq/Ollama/Cartesia provider and valid server-side IDs; verify credentials and network access without exposing secrets in logs.
- **Cookie session fails in HTTPS Preview:** use the Preview command's explicit `SameSite=None; Secure` configuration and verify browser third-party-cookie policy. Use `pnpm dev:local` only for plain HTTP localhost.
- **Liveness is healthy while readiness is unavailable:** liveness intentionally stays independent; readiness remains unavailable while Neon is unconfigured, the startup migration has not completed, or the runtime database cannot be reached. Model/LLM/TTS availability is reported separately and does not by itself fail database readiness.

## Future improvements

With an ethically collected, representative dataset and measured baseline in place, evaluate signer-diverse vocabulary quality, calibrate unknown rejection against a true labeled unknown set, add carefully scoped temporal-model research for dynamic signs, improve assistive-device testing with Deaf and hard-of-hearing users, and operationalize protected model-asset storage/versioning. Do not expand language or vocabulary claims without data and validation.
