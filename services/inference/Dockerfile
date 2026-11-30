FROM python:3.12.8-slim

RUN apt-get update && apt-get install -y --no-install-recommends \
    libgl1 \
    libglib2.0-0 \
    && rm -rf /var/lib/apt/lists/*

COPY --from=ghcr.io/astral-sh/uv:0.5.14 /uv /usr/local/bin/uv

ENV UV_HTTP_TIMEOUT=300 \
    UV_CONCURRENT_DOWNLOADS=2

ARG TORCH_INDEX_URL=https://download.pytorch.org/whl/cpu

WORKDIR /app/services/inference

COPY pyproject.toml ./
RUN uv sync --no-install-project --extra-index-url ${TORCH_INDEX_URL} --index-strategy unsafe-best-match

COPY src ./src
COPY tests ./tests
RUN uv sync --extra-index-url ${TORCH_INDEX_URL} --index-strategy unsafe-best-match

ENV PATH="/app/services/inference/.venv/bin:$PATH"
ENV PYTHONPATH="/app/services/inference/src"

EXPOSE 8001

CMD ["uvicorn", "safesite_inference.service:app", "--host", "0.0.0.0", "--port", "8001"]
