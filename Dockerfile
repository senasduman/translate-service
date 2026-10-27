# syntax=docker/dockerfile:1

FROM node:24-alpine AS web
WORKDIR /src/clients/web
RUN npm install --global pnpm@10
COPY clients/web/package.json clients/web/pnpm-lock.yaml ./
RUN pnpm install --frozen-lockfile
COPY clients/web/ ./
ARG VITE_TURNSTILE_MODE=live
ARG VITE_TURNSTILE_SITE_KEY=
ENV VITE_TURNSTILE_MODE=${VITE_TURNSTILE_MODE}
ENV VITE_TURNSTILE_SITE_KEY=${VITE_TURNSTILE_SITE_KEY}
RUN case "$VITE_TURNSTILE_MODE" in \
      mock) ;; \
      live) \
        if [ -z "$VITE_TURNSTILE_SITE_KEY" ]; then \
          echo "VITE_TURNSTILE_SITE_KEY is required when VITE_TURNSTILE_MODE=live" >&2; \
          exit 1; \
        fi \
        ;; \
      *) echo "VITE_TURNSTILE_MODE must be live or mock" >&2; exit 1 ;; \
    esac
RUN pnpm build

FROM ghcr.io/astral-sh/uv:python3.12-bookworm-slim AS runtime
# Apply Debian security updates available at build time. The base tag can lag
# behind the bookworm security archive; an image scan gates the result.
RUN apt-get update \
    && apt-get upgrade -y --no-install-recommends \
    && rm -rf /var/lib/apt/lists/*
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    PATH="/app/.venv/bin:$PATH"
WORKDIR /app

COPY pyproject.toml uv.lock README.md LICENSE ./
RUN uv sync --frozen --no-dev --no-install-project

COPY src ./src
COPY migrations ./migrations
COPY alembic.ini ./
RUN uv sync --frozen --no-dev

COPY --from=web /src/clients/web/dist ./web
ENV WEB_DIST_PATH=/app/web

RUN useradd --system --home-dir /app --shell /usr/sbin/nologin appuser \
    && chown -R appuser:appuser /app
USER appuser

EXPOSE 8000
# Render injects PORT (10000 by default); local image runs keep 8000.
CMD ["sh", "-c", "exec uvicorn translaguard.bootstrap:create_app --factory --host 0.0.0.0 --port \"${PORT:-8000}\" --workers 1"]
