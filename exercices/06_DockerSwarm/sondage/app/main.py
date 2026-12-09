"""Sondage : une question, des choix, des votes stockés dans Redis (FastAPI)."""
import json
import os
import platform
import socket
import time
from pathlib import Path

import redis
from fastapi import FastAPI
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel

APP_VERSION = os.environ.get("APP_VERSION", "dev")
CONFIG_PATH = os.environ.get("SONDAGE_CONFIG", "/etc/sondage/sondage.json")
REDIS_HOST = os.environ.get("REDIS_HOST", "redis")
STATIC = Path(__file__).parent / "static"
DEMARRAGE = time.time()


def lire_parametre(nom, defaut=None):
    """Convention « _FILE » : NOM_FILE désigne un fichier qui contient la valeur (secret Docker)."""
    fichier = os.environ.get(f"{nom}_FILE")
    if fichier:
        return Path(fichier).read_text(encoding="utf-8").strip()
    return os.environ.get(nom, defaut)


def charger_config():
    """Lit et valide la configuration du sondage. Renvoie (config, erreur)."""
    try:
        with open(CONFIG_PATH, encoding="utf-8") as f:
            cfg = json.load(f)
    except (OSError, ValueError) as e:
        return None, f"{CONFIG_PATH} illisible : {e}"
    if not isinstance(cfg, dict) or not isinstance(cfg.get("question"), str) or not cfg["question"].strip():
        return None, f"{CONFIG_PATH} : clé « question » manquante ou vide"
    choix = cfg.get("choix")
    if not isinstance(choix, list) or len(choix) < 2 or not all(isinstance(c, str) and c for c in choix):
        return None, f"{CONFIG_PATH} : « choix » doit être une liste d'au moins deux textes"
    return cfg, None


# La configuration est lue UNE fois, au démarrage : la changer impose un nouveau conteneur
CONFIG, ERREUR_CONFIG = charger_config()
if ERREUR_CONFIG:
    print(f"sondage {APP_VERSION} sur {socket.gethostname()} : ERREUR DE CONFIGURATION : {ERREUR_CONFIG}", flush=True)
else:
    print(f"sondage {APP_VERSION} sur {socket.gethostname()} : configuration {CONFIG_PATH} chargée "
          f"({len(CONFIG['choix'])} choix), Redis attendu sur {REDIS_HOST}:6379", flush=True)

# Connexion paresseuse : aucune connexion n'est ouverte avant la première requête
r = redis.Redis(host=REDIS_HOST, port=6379, password=lire_parametre("REDIS_PASSWORD"),
                socket_connect_timeout=1, socket_timeout=1, decode_responses=True)
CLE = "sondage:votes"

app = FastAPI(title="Sondage", version=APP_VERSION)


class Vote(BaseModel):
    choix: str


def indisponible(e):
    return JSONResponse({"erreur": f"Redis indisponible ({type(e).__name__} : {e})"}, status_code=503)


@app.get("/", include_in_schema=False)
def accueil():
    return FileResponse(STATIC / "index.html")


@app.get("/api/sondage")
def sondage():
    if ERREUR_CONFIG:
        return JSONResponse({"erreur": ERREUR_CONFIG}, status_code=503)
    return {"question": CONFIG["question"], "choix": CONFIG["choix"]}


@app.post("/api/votes", status_code=201)
def voter(vote: Vote):
    if ERREUR_CONFIG:
        return JSONResponse({"erreur": ERREUR_CONFIG}, status_code=503)
    if vote.choix not in CONFIG["choix"]:
        return JSONResponse({"erreur": f"choix inconnu : {vote.choix}"}, status_code=400)
    try:
        total = r.hincrby(CLE, vote.choix, 1)
    except redis.RedisError as e:
        return indisponible(e)
    return {"choix": vote.choix, "votes": total, "par": socket.gethostname()}


@app.get("/api/resultats")
def resultats():
    if ERREUR_CONFIG:
        return JSONResponse({"erreur": ERREUR_CONFIG}, status_code=503)
    try:
        stockes = r.hgetall(CLE)
    except redis.RedisError as e:
        return indisponible(e)
    res = {c: int(stockes.get(c, 0)) for c in CONFIG["choix"]}
    return {"question": CONFIG["question"], "resultats": res, "total": sum(res.values())}


@app.get("/api/info")
def info():
    try:
        r.ping()
        etat_redis = "ok"
    except redis.RedisError as e:
        etat_redis = f"indisponible ({type(e).__name__})"
    return {
        "version": APP_VERSION,
        "hostname": socket.gethostname(),
        "python": platform.python_version(),
        "config": CONFIG_PATH,
        "question": CONFIG["question"] if CONFIG else None,
        "redis": etat_redis,
        "uptime": round(time.time() - DEMARRAGE),
    }


@app.get("/health")
def health():
    """Santé du processus : la configuration est-elle valide ? (Redis n'est volontairement PAS testé.)"""
    if ERREUR_CONFIG:
        return JSONResponse({"status": "erreur", "detail": ERREUR_CONFIG}, status_code=503)
    return {"status": "ok"}
