"""Petit outil en ligne de commande : python -m app.cli list | low <seuil>"""
import sys

from app.db import connect


def main(argv: list[str]) -> int:
    if not argv or argv[0] not in ("list", "low"):
        print("usage : python -m app.cli list | low <seuil>")
        return 2
    threshold = int(argv[1]) if argv[0] == "low" and len(argv) > 1 else None
    with connect() as conn:
        rows = conn.execute("SELECT id, name, quantity FROM items ORDER BY id").fetchall()
    for r in rows:
        if threshold is None or r["quantity"] < threshold:
            print(f"{r['id']:>3}  {r['name']:<20} {r['quantity']:>5}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
