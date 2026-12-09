"""Galerie : partage d'images entre collègues (FastAPI).

Application écrite « pour un seul serveur » : à vous de trouver où elle garde son état.
"""
import json
import os
import secrets
import socket
import time
from datetime import datetime, timezone
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse, Response

APP_VERSION = os.environ.get("APP_VERSION", "dev")
STOCKAGE = os.environ.get("STOCKAGE", "memoire")            # memoire | redis
REDIS_URL = os.environ.get("REDIS_URL", "redis://redis:6379/0")
FICHIERS_DIR = Path(os.environ.get("FICHIERS_DIR", "/app/fichiers"))
JOURNAL = os.environ.get("JOURNAL", "/app/journaux/acces.log")  # chemin d'un fichier, ou « - » (sortie standard)
HOTE = socket.gethostname()
STATIC = Path(__file__).parent / "static"
DUREE_SESSION = 3600


# ---------------------------------------------------------------- stockage
class StockageMemoire:
    """Sessions et métadonnées dans des dictionnaires Python (mémoire du processus)."""

    def __init__(self):
        self.sessions, self.images = {}, {}

    def creer_session(self, jeton, nom):
        self.sessions[jeton] = nom

    def session(self, jeton):
        return self.sessions.get(jeton)

    def supprimer_session(self, jeton):
        self.sessions.pop(jeton, None)

    def ajouter_image(self, nom, meta):
        self.images[nom] = meta

    def lister_images(self):
        return list(self.images.values())

    def decrire(self):
        return f"mémoire ({len(self.sessions)} session(s), {len(self.images)} image(s))"


class StockageRedis:
    """Sessions (avec expiration) et métadonnées dans Redis, partagées par toutes les répliques."""

    def __init__(self, url):
        import redis
        self.r = redis.Redis.from_url(url, socket_connect_timeout=2, socket_timeout=2, decode_responses=True)

    def creer_session(self, jeton, nom):
        self.r.set(f"galerie:session:{jeton}", nom, ex=DUREE_SESSION)

    def session(self, jeton):
        return self.r.get(f"galerie:session:{jeton}")

    def supprimer_session(self, jeton):
        self.r.delete(f"galerie:session:{jeton}")

    def ajouter_image(self, nom, meta):
        self.r.hset("galerie:images", nom, json.dumps(meta))

    def lister_images(self):
        return [json.loads(v) for v in self.r.hvals("galerie:images")]

    def decrire(self):
        return f"redis ({REDIS_URL})"


stock = StockageRedis(REDIS_URL) if STOCKAGE == "redis" else StockageMemoire()
FICHIERS_DIR.mkdir(parents=True, exist_ok=True)
if JOURNAL != "-":
    Path(JOURNAL).parent.mkdir(parents=True, exist_ok=True)
print(f"galerie {APP_VERSION} sur {HOTE} : stockage {STOCKAGE}, fichiers dans {FICHIERS_DIR}, "
      f"journal d'accès {'sur la sortie standard' if JOURNAL == '-' else 'dans ' + JOURNAL}", flush=True)

app = FastAPI(title="Galerie", version=APP_VERSION)


# ---------------------------------------------------------------- journal d'accès
@app.middleware("http")
async def journal_acces(request: Request, call_next):
    debut = time.perf_counter()
    reponse = await call_next(request)
    ligne = (f'{request.client.host if request.client else "-"} - [{datetime.now(timezone.utc):%d/%b/%Y:%H:%M:%S +0000}] '
             f'"{request.method} {request.url.path}" {reponse.status_code} {(time.perf_counter() - debut) * 1000:.1f}ms {HOTE}')
    if JOURNAL == "-":
        print(ligne, flush=True)
    else:
        with open(JOURNAL, "a", encoding="utf-8") as f:
            f.write(ligne + "\n")
    reponse.headers["X-Servi-Par"] = HOTE
    return reponse


def utilisateur(request: Request):
    jeton = request.cookies.get("galerie_session")
    return stock.session(jeton) if jeton else None


def non_connecte():
    return JSONResponse({"erreur": "non connecté", "par": HOTE}, status_code=401)


# ---------------------------------------------------------------- routes
@app.get("/", include_in_schema=False)
def accueil():
    return FileResponse(STATIC / "index.html")


@app.post("/api/connexion")
async def connexion(request: Request):
    corps = await request.json()
    nom = str(corps.get("nom", "")).strip()
    if not nom:
        return JSONResponse({"erreur": "nom obligatoire"}, status_code=400)
    jeton = secrets.token_urlsafe(16)
    stock.creer_session(jeton, nom)
    reponse = JSONResponse({"nom": nom, "par": HOTE})
    reponse.set_cookie("galerie_session", jeton, httponly=True, samesite="lax", max_age=DUREE_SESSION)
    return reponse


@app.get("/api/moi")
def moi(request: Request):
    nom = utilisateur(request)
    return {"nom": nom, "par": HOTE} if nom else non_connecte()


@app.post("/api/deconnexion")
def deconnexion(request: Request):
    jeton = request.cookies.get("galerie_session")
    if jeton:
        stock.supprimer_session(jeton)
    reponse = JSONResponse({"deconnecte": True, "par": HOTE})
    reponse.delete_cookie("galerie_session")
    return reponse


@app.put("/api/images/{nom}", status_code=201)
async def deposer(nom: str, request: Request):
    auteur = utilisateur(request)
    if not auteur:
        return non_connecte()
    if "/" in nom or nom.startswith("."):
        return JSONResponse({"erreur": "nom de fichier invalide"}, status_code=400)
    contenu = await request.body()
    (FICHIERS_DIR / nom).write_bytes(contenu)
    meta = {"nom": nom, "auteur": auteur, "taille": len(contenu),
            "date": datetime.now(timezone.utc).isoformat(timespec="seconds"), "par": HOTE}
    stock.ajouter_image(nom, meta)
    return meta


@app.get("/api/images")
def lister():
    images = sorted(stock.lister_images(), key=lambda m: m["date"])
    return {"images": images, "par": HOTE}


@app.get("/images/{nom}")
def image(nom: str):
    chemin = FICHIERS_DIR / nom
    if "/" in nom or not chemin.is_file():
        return JSONResponse({"erreur": f"{nom} introuvable sur {HOTE}"}, status_code=404)
    return FileResponse(chemin)


@app.get("/api/info")
def info():
    return {"version": APP_VERSION, "hostname": HOTE, "stockage": stock.decrire(),
            "fichiers": str(FICHIERS_DIR), "journal": JOURNAL}


@app.get("/health")
def health():
    return Response("ok\n", media_type="text/plain")


if __name__ == "__main__":
    import uvicorn
    # HOST : 0.0.0.0 (toutes les interfaces) par défaut ; 127.0.0.1 = joignable uniquement depuis le conteneur
    uvicorn.run(app, host=os.environ.get("HOST", "0.0.0.0"), port=int(os.environ.get("PORT", "8000")),
                access_log=False)
