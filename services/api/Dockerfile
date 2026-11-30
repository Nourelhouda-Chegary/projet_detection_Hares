# Stage 1: build virtual environment
FROM python:3.12.8-slim AS builder

COPY --from=ghcr.io/astral-sh/uv:0.5.14 /uv /usr/local/bin/uv

ENV UV_HTTP_TIMEOUT=300
WORKDIR /app/services/api

COPY pyproject.toml ./
RUN uv sync --no-install-project --no-dev

COPY src ./src
RUN uv sync --no-dev

# Stage 2: minimal runtime image
FROM python:3.12.8-slim AS runtime

WORKDIR /app/services/api

COPY --from=builder /app/services/api/.venv ./.venv
COPY src ./src
COPY alembic ./alembic
COPY alembic.ini ./

ENV PATH="/app/services/api/.venv/bin:$PATH"
ENV PYTHONPATH="/app/services/api/src"

EXPOSE 8000

CMD ["sh", "-c", "alembic upgrade head && uvicorn safesite_api.api.asgi:app --host 0.0.0.0 --port 8000"]
