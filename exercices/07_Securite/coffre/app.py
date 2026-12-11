"""Coffre : petit service de notes protégé par un jeton d'API.

Bibliothèque standard Python uniquement (aucune dépendance).

  GET  /health   -> ok
  GET  /audit    -> ce que le conteneur a le droit de faire (utilisateur, capabilities...)
  GET  /notes    -> liste des notes
  POST /notes    -> ajoute une note (corps = texte), en-tête « Authorization: Bearer <jeton> »
"""
import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PORT = int(os.environ.get("PORT", "8000"))
DATA_DIR = os.environ.get("DATA_DIR", "/data")
FICHIER_NOTES = os.path.join(DATA_DIR, "notes.txt")


def lire_jeton():
    """Le jeton vient d'un fichier (API_TOKEN_FILE) ou, à défaut, d'une variable (API_TOKEN)."""
    fichier = os.environ.get("API_TOKEN_FILE")
    if fichier:
        with open(fichier) as f:
            return f.read().strip(), f"fichier {fichier}"
    if os.environ.get("API_TOKEN"):
        return os.environ["API_TOKEN"], "variable d'environnement API_TOKEN"
    return None, "absent"


JETON, ORIGINE_JETON = lire_jeton()


def statut_processus():
    """Quelques lignes de /proc/self/status : capabilities, no_new_privs, seccomp."""
    valeurs = {}
    with open("/proc/self/status") as f:
        for ligne in f:
            cle, _, val = ligne.partition(":")
            if cle in ("CapEff", "NoNewPrivs", "Seccomp"):
                valeurs[cle] = val.strip()
    return valeurs


def peut_ecrire(chemin):
    essai = os.path.join(chemin, ".essai-ecriture")
    try:
        with open(essai, "w") as f:
            f.write("x")
        os.remove(essai)
        return True
    except OSError:
        return False


def audit():
    st = statut_processus()
    return {
        "uid": os.getuid(),
        "gid": os.getgid(),
        "capabilities_effectives": st.get("CapEff"),
        "no_new_privs": st.get("NoNewPrivs") == "1",
        "seccomp": {"0": "désactivé", "1": "strict", "2": "filtre"}.get(st.get("Seccomp"), "?"),
        "racine_inscriptible": peut_ecrire("/"),
        "donnees_inscriptibles": peut_ecrire(DATA_DIR),
        "socket_docker_monte": os.path.exists("/var/run/docker.sock"),
        "jeton": ORIGINE_JETON,
    }


class Gestionnaire(BaseHTTPRequestHandler):
    def _repondre(self, code, contenu):
        corps = (json.dumps(contenu, ensure_ascii=False, indent=2) + "\n").encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(corps)))
        self.end_headers()
        self.wfile.write(corps)

    def do_GET(self):
        if self.path == "/health":
            self._repondre(200, "ok")
        elif self.path == "/audit":
            self._repondre(200, audit())
        elif self.path == "/notes":
            try:
                with open(FICHIER_NOTES) as f:
                    notes = [l.rstrip("\n") for l in f]
            except FileNotFoundError:
                notes = []
            self._repondre(200, notes)
        else:
            self._repondre(404, {"erreur": "introuvable"})

    def do_POST(self):
        if self.path != "/notes":
            return self._repondre(404, {"erreur": "introuvable"})
        if not JETON or self.headers.get("Authorization") != f"Bearer {JETON}":
            return self._repondre(401, {"erreur": "jeton invalide"})
        texte = self.rfile.read(int(self.headers.get("Content-Length", 0))).decode().strip()
        try:
            with open(FICHIER_NOTES, "a") as f:
                f.write(texte.replace("\n", " ") + "\n")
        except OSError as e:
            return self._repondre(500, {"erreur": str(e)})
        self._repondre(201, {"ajoutee": texte})

    def log_message(self, fmt, *args):
        print(f"{self.address_string()} {fmt % args}", flush=True)


if __name__ == "__main__":
    print(f"Coffre à l'écoute sur le port {PORT} (jeton : {ORIGINE_JETON})", flush=True)
    ThreadingHTTPServer(("0.0.0.0", PORT), Gestionnaire).serve_forever()
