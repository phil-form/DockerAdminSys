# syntax=docker/dockerfile:1
FROM python:3.13-slim

ARG APP_VERSION=dev
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    APP_VERSION=${APP_VERSION}

WORKDIR /app
COPY requirements.txt .
RUN --mount=type=cache,target=/root/.cache/pip pip install -r requirements.txt \
 && useradd --system --uid 10001 --no-create-home app \
 && mkdir -p /app/fichiers /app/journaux && chown app /app/fichiers /app/journaux
COPY app/ app/

USER app
EXPOSE 8000
CMD ["python", "-m", "app.main"]
