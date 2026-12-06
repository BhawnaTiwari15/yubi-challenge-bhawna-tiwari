# Production image: pinned base, pinned deps, non-root user, tests run as part of `docker run`.
FROM python:3.12.8-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PYTHONPATH=/app/src:/app

WORKDIR /app
COPY requirements.lock .
RUN pip install --no-deps -r requirements.lock

COPY src/ src/
COPY tests/ tests/
COPY benchmarks/ benchmarks/
COPY data/ data/
COPY pyproject.toml README.md SUBMISSION.md Dockerfile scripts/entrypoint.sh ./
RUN useradd --create-home engine && chown -R engine /app && chmod +x entrypoint.sh
USER engine

ENTRYPOINT ["./entrypoint.sh"]
