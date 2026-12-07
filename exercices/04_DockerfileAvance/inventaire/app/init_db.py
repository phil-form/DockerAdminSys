"""Initialisation de la base : python -m app.init_db"""
import os

from app.db import db_path, init_db

if __name__ == "__main__":
    seed = os.environ.get("DB_SEED", "true").lower() == "true"
    n = init_db(seed=seed)
    print(f"base {db_path()} prête : {n} article(s)")
