# Google Antigravity SDK agent for OpenBot, on Cloud Run.
# slim, not alpine: the google-antigravity wheel bundles a Go `localharness` built against glibc.
FROM python:3.12-slim
COPY --from=ghcr.io/astral-sh/uv:0.11 /uv /usr/local/bin/uv
WORKDIR /app
# Dependencies first, so editing the agent does not reinstall them.
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project
COPY src ./src
RUN uv sync --frozen --no-dev
# Short, stable paths for the harness (long workspace paths make tool calls fail).
RUN mkdir -p /srv/w /srv/ag
ENV PATH="/app/.venv/bin:$PATH" ANTIGRAVITY_WORKSPACE=/srv/w ANTIGRAVITY_SAVE_DIR=/srv/ag HOME=/srv
# Cloud Run sets PORT (8080). Bind 0.0.0.0 (uvicorn on `::` refuses 127.0.0.1, OpenBot's Dockerfile notes).
CMD ["sh", "-c", "uvicorn ${APP_MODULE:-pr_review.server:app} --host 0.0.0.0 --port ${PORT:-8080}"]
