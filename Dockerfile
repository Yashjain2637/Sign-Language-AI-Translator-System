FROM node:22-alpine AS frontend-build
WORKDIR /app
RUN corepack enable && corepack prepare pnpm@11.25.0 --activate
COPY package.json pnpm-workspace.yaml pnpm-lock.yaml ./
COPY frontend/package.json ./frontend/package.json
RUN pnpm install --frozen-lockfile
COPY frontend ./frontend
RUN pnpm --filter signai-frontend build

FROM python:3.11-slim AS runtime
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app/backend \
    PORT=3000 \
    APP_ENV=production
WORKDIR /app
COPY backend/requirements.txt /app/backend/requirements.txt
RUN python -m pip install --no-cache-dir --requirement /app/backend/requirements.txt \
    && groupadd --system --gid 10001 signai \
    && useradd --system --uid 10001 --gid signai --home-dir /app signai
COPY backend /app/backend
COPY --from=frontend-build /app/frontend/dist /app/backend/app/static
RUN chown -R signai:signai /app
USER signai
EXPOSE 3000
CMD ["sh", "-c", "exec uvicorn app.main:app --app-dir backend --host 0.0.0.0 --port ${PORT:-3000}"]
