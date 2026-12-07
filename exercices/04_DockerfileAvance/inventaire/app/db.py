"""Accès à la base SQLite (fichier défini par DB_PATH)."""
import os
import sqlite3

SCHEMA = """
CREATE TABLE IF NOT EXISTS items (
    id        INTEGER PRIMARY KEY AUTOINCREMENT,
    name      TEXT    NOT NULL UNIQUE,
    quantity  INTEGER NOT NULL DEFAULT 0 CHECK (quantity >= 0)
);
"""

SEED = [("Clavier", 12), ("Souris", 30), ("Écran 27 pouces", 4)]


def db_path() -> str:
    return os.environ.get("DB_PATH", "inventaire.db")


def connect() -> sqlite3.Connection:
    conn = sqlite3.connect(db_path())
    conn.row_factory = sqlite3.Row
    return conn


def init_db(seed: bool = True) -> int:
    """Crée le schéma ; insère les articles de démonstration si la table est vide.
    Renvoie le nombre d'articles."""
    with connect() as conn:
        conn.executescript(SCHEMA)
        count = conn.execute("SELECT count(*) FROM items").fetchone()[0]
        if seed and count == 0:
            conn.executemany("INSERT INTO items (name, quantity) VALUES (?, ?)", SEED)
            count = len(SEED)
    return count
