# syntax=docker/dockerfile:1
FROM python:3.13-slim

ARG APP_VERSION=dev
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    APP_VERSION=${APP_VERSION}
LABEL org.opencontainers.image.title=sondage \
      org.opencontainers.image.version=${APP_VERSION}

WORKDIR /app
COPY requirements.txt .
RUN --mount=type=cache,target=/root/.cache/pip pip install -r requirements.txt \
 && useradd --system --uid 10001 --no-create-home app
COPY app/ app/
# Configuration par défaut (remplaçable : variable SONDAGE_CONFIG, ou fichier monté par-dessus)
COPY sondage.json /etc/sondage/sondage.json

USER app
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
