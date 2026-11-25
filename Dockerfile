# One image for both services (API and UI); docker-compose.yml picks the command.
# Data is NOT baked in: data/ and db/ are built locally (`make build`) and mounted read-only,
# because scraped data is not redistributed (architecture §12).
FROM python:3.12-slim

COPY --from=ghcr.io/astral-sh/uv:0.13.6 /uv /usr/local/bin/uv
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PROJECT_ENVIRONMENT=/opt/venv \
    PATH="/opt/venv/bin:$PATH" \
    PYTHONUNBUFFERED=1 \
    FASTEMBED_CACHE_PATH=/app/.cache/fastembed

WORKDIR /app

# Dependencies first, so code changes do not reinstall them.
COPY pyproject.toml uv.lock README.md ./
RUN uv sync --frozen --no-dev --no-install-project

COPY config ./config
COPY src ./src
RUN uv sync --frozen --no-dev

RUN useradd --create-home --uid 1000 app && mkdir -p /app/.cache && chown -R app /app/.cache
USER app

EXPOSE 8000 8501
CMD ["uvicorn", "tactiq.api.app:app", "--host", "0.0.0.0", "--port", "8000"]
