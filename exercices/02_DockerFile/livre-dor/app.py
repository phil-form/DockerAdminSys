"""Livre d'or : petite application web Flask.

Les messages sont gardés en mémoire : ils disparaissent au redémarrage.
"""
import os
import socket
from datetime import datetime

from flask import Flask, redirect, render_template, request, url_for

app = Flask(__name__)

# Titre de la page, modifiable par variable d'environnement
TITLE = os.environ.get("APP_TITLE", "Livre d'or")
# Port d'écoute, modifiable par variable d'environnement
PORT = int(os.environ.get("APP_PORT", "5000"))

messages = []


@app.route("/")
def index():
    return render_template(
        "index.html",
        title=TITLE,
        messages=reversed(messages),
        hostname=socket.gethostname(),
    )


@app.route("/messages", methods=["POST"])
def add_message():
    name = request.form.get("name", "").strip() or "Anonyme"
    text = request.form.get("text", "").strip()
    if text:
        messages.append(
            {"name": name, "text": text, "date": datetime.now().strftime("%d/%m/%Y %H:%M")}
        )
    return redirect(url_for("index"))


@app.route("/health")
def health():
    return {"status": "ok", "messages": len(messages)}


if __name__ == "__main__":
    # 0.0.0.0 : écoute sur toutes les interfaces
    app.run(host="0.0.0.0", port=PORT)
