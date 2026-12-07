# Dockerfile FOURNI — l'application fonctionne, mais l'image n'a jamais été scannée…
FROM python:3.13

# Outils de diagnostic « bien pratiques » pour déboguer en production
RUN apt-get update && apt-get install -y vim sqlite3 \
 && rm -rf /var/lib/apt/lists/*

# gosu : lancer l'application avec un utilisateur non privilégié depuis le script d'entrée
ARG TARGETARCH
ADD --chmod=755 https://github.com/tianon/gosu/releases/download/1.14/gosu-${TARGETARCH} /usr/local/bin/gosu
RUN useradd --uid 10001 --no-create-home app

WORKDIR /app
COPY . .
RUN pip install -r requirements-dev.txt

ENV APP_ENV=production \
    DB_PATH=/data/inventaire.db
RUN mkdir /data
EXPOSE 8000
ENTRYPOINT ["./docker-entrypoint.sh"]
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
