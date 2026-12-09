#!/usr/bin/env bash
# Interroge le sondage 5 fois par seconde et résume chaque seconde : versions servies et erreurs.
#   ./charge.sh [URL] [durée en secondes]
#   ex. : ./charge.sh http://localhost:8000 60
URL="${1:-http://localhost:8000}"
DUREE="${2:-30}"
fin=$((SECONDS + DUREE))
while [ "$SECONDS" -lt "$fin" ]; do
  t=$(date +%T)
  for _ in 1 2 3 4 5; do
    curl -s -m 1 "$URL/api/info" | grep -o '"version":"[^"]*"' | cut -d'"' -f4 || true
    sleep 0.2
  done | awk -v t="$t" '{ n[$0 == "" ? "ERREUR" : "v" $0]++; tot++ }
         END { printf "%s", t; for (k in n) printf " %s×%d", k, n[k]; if (tot < 5) printf " ERREUR×%d", 5 - tot; print "" }'
done
