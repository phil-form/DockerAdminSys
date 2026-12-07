#!/bin/sh
# Script d'entrée : prépare la base AVANT de lancer la commande (CMD ou arguments de docker run)
set -e

# 0. Lancé en root ? On prépare /data, puis on se relance avec l'utilisateur "app" (gosu)
if [ "$(id -u)" = "0" ] && command -v gosu >/dev/null 2>&1; then
    chown -R app:app /data
    exec gosu app "$0" "$@"
fi

# 1. Contrôle de la configuration
if [ "$APP_ENV" = "production" ] && [ "${DB_SEED:-true}" = "true" ]; then
    echo "attention : DB_SEED=true en production (articles de démonstration)"
fi

# 2. Initialisation de la base (idempotente : CREATE TABLE IF NOT EXISTS)
python -m app.init_db

# 3. Remplacement du shell par la commande demandée
echo "lancement : $* (utilisateur $(id -un))"
exec "$@"
