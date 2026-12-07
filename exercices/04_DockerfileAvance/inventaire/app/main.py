"""API d'inventaire (FastAPI)."""
import os
import platform
import socket
import sqlite3

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from app.db import connect, db_path

APP_VERSION = os.environ.get("APP_VERSION", "dev")
APP_ENV = os.environ.get("APP_ENV", "development")

app = FastAPI(title="Inventaire", version=APP_VERSION)


class ItemIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    quantity: int = Field(default=0, ge=0)


class QuantityIn(BaseModel):
    quantity: int = Field(ge=0)


@app.get("/items")
def list_items():
    with connect() as conn:
        return [dict(r) for r in conn.execute("SELECT id, name, quantity FROM items ORDER BY id")]


@app.get("/items/{item_id}")
def get_item(item_id: int):
    with connect() as conn:
        row = conn.execute("SELECT id, name, quantity FROM items WHERE id = ?", (item_id,)).fetchone()
    if row is None:
        raise HTTPException(404, f"Article {item_id} introuvable")
    return dict(row)


@app.post("/items", status_code=201)
def create_item(item: ItemIn):
    try:
        with connect() as conn:
            cur = conn.execute("INSERT INTO items (name, quantity) VALUES (?, ?)", (item.name, item.quantity))
            return {"id": cur.lastrowid, **item.model_dump()}
    except sqlite3.IntegrityError:
        raise HTTPException(409, f"L'article « {item.name} » existe déjà")


@app.patch("/items/{item_id}")
def update_quantity(item_id: int, body: QuantityIn):
    with connect() as conn:
        cur = conn.execute("UPDATE items SET quantity = ? WHERE id = ?", (body.quantity, item_id))
    if cur.rowcount == 0:
        raise HTTPException(404, f"Article {item_id} introuvable")
    return get_item(item_id)


@app.delete("/items/{item_id}", status_code=204)
def delete_item(item_id: int):
    with connect() as conn:
        cur = conn.execute("DELETE FROM items WHERE id = ?", (item_id,))
    if cur.rowcount == 0:
        raise HTTPException(404, f"Article {item_id} introuvable")


@app.get("/info")
def info():
    return {
        "version": APP_VERSION,
        "environment": APP_ENV,
        "hostname": socket.gethostname(),
        "python": platform.python_version(),
        "database": db_path(),
        "user": os.getuid(),
    }


@app.get("/health")
def health():
    try:
        with connect() as conn:
            conn.execute("SELECT 1 FROM items LIMIT 1")
    except sqlite3.Error as e:
        raise HTTPException(503, f"base indisponible : {e}")
    return {"status": "ok"}
