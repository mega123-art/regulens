"""The PostgreSQL part: which documents were loaded, and their parent sections."""
import hashlib
import json
import os
from functools import partial
from pathlib import Path

import psycopg
from psycopg.types.json import Jsonb

# Start it with: docker compose up -d
URL = os.environ.get("DATABASE_URL", "postgresql://regulens:regulens@127.0.0.1:5436/regulens")

TABLES = """
CREATE TABLE IF NOT EXISTS documents (
    source    text PRIMARY KEY,
    title     text NOT NULL,
    path      text NOT NULL,
    sha256    text NOT NULL,          -- fingerprint of the file's contents
    status    text,                   -- only DemoPay files record one
    loaded_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS parents (
    id     text PRIMARY KEY,
    source text NOT NULL REFERENCES documents,
    data   jsonb NOT NULL             -- the whole section: text, pages, title and so on
);
"""


def fingerprint(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def save(documents, parents):
    """Replace both tables in one transaction: all of it is saved, or none of it.

    documents: dicts with source, title, path and status. parents: dicts as chunk.py builds them.
    Returns (new, changed, removed) document names, compared with what was stored before.
    """
    hashes = {d["source"]: fingerprint(d["path"]) for d in documents}
    as_json = partial(json.dumps, default=str, ensure_ascii=False)  # default=str: dates
    # Leaving this block normally commits; an error rolls everything back.
    with psycopg.connect(URL) as connection:
        connection.execute(TABLES)
        before = dict(connection.execute("SELECT source, sha256 FROM documents").fetchall())
        connection.execute("DELETE FROM parents")
        connection.execute("DELETE FROM documents")
        for d in documents:
            connection.execute(
                "INSERT INTO documents (source, title, path, sha256, status) VALUES (%s, %s, %s, %s, %s)",
                (d["source"], d["title"], str(d["path"]), hashes[d["source"]], d["status"]),
            )
        for p in parents:
            connection.execute(
                "INSERT INTO parents (id, source, data) VALUES (%s, %s, %s)",
                (p["id"], p["source"], Jsonb(p, dumps=as_json)),
            )
    return (
        sorted(hashes.keys() - before.keys()),
        sorted(s for s in hashes.keys() & before.keys() if hashes[s] != before[s]),
        sorted(before.keys() - hashes.keys()),
    )


def sections(ids):
    """Fetch these parent sections, in the order asked for."""
    with psycopg.connect(URL) as connection:  # ponytail: one connection per question, pool if traffic grows
        found = dict(connection.execute("SELECT id, data FROM parents WHERE id = ANY(%s)", (ids,)).fetchall())
    # A missing id means Qdrant and PostgreSQL disagree; failing loudly is right.
    return [found[i] for i in ids]


def documents(role):
    """The documents this role may read. Others are left out, so their names never leave here."""
    with psycopg.connect(URL) as connection:
        rows = connection.execute(
            """SELECT DISTINCT ON (source) source, data->>'title', data->>'status', data->>'classification'
               FROM parents WHERE data->'allowed_roles' ? %s ORDER BY source""", (role,)).fetchall()
    return [dict(zip(("source", "title", "status", "classification"), row)) for row in rows]
