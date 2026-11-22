# HPO paketinin saklandığı yer: hpo_package tablosu.
#   DATABASE_URL varsa: Neon (Postgres), konuşmaların saklandığı veritabanının aynısı.
#   Yoksa: hpo.db adlı SQLite dosyası (yerel deneme ve testler).
# Yalnızca son iki sürüm tutulur.

import sqlite3
from datetime import datetime, timezone

import psycopg

from app.config import settings

KEEP_VERSIONS = 2

CREATE_TABLE = """
CREATE TABLE IF NOT EXISTS hpo_package (
    version TEXT PRIMARY KEY,
    created_at TEXT NOT NULL,
    size_bytes INTEGER NOT NULL,
    data BYTEA NOT NULL
)
"""

# Sunucu paketi her indirmede veritabanından tekrar çekmesin diye son paket bellekte tutulur.
cache = {"version": None, "data": None}


def using_postgres():
    return settings.database_url is not None


def connect():
    if using_postgres():
        return psycopg.connect(settings.database_url.get_secret_value(), autocommit=True)
    return sqlite3.connect(settings.hpo_db)


def run(connection, query, params=()):
    # SQLite parametre yeri olarak "?", Postgres "%s" bekler.
    if using_postgres():
        query = query.replace("?", "%s")
    cursor = connection.cursor()
    cursor.execute(query, params)
    return cursor


def save_package(version, data):
    created_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    connection = connect()
    try:
        run(connection, CREATE_TABLE)
        run(connection, "DELETE FROM hpo_package WHERE version = ?", (version,))
        run(connection, "INSERT INTO hpo_package (version, created_at, size_bytes, data) VALUES (?, ?, ?, ?)",
            (version, created_at, len(data), data))
        # En yeni iki sürüm dışındakiler silinir.
        rows = run(connection, "SELECT version FROM hpo_package ORDER BY created_at DESC, version DESC").fetchall()
        for row in rows[KEEP_VERSIONS:]:
            run(connection, "DELETE FROM hpo_package WHERE version = ?", (row[0],))
        connection.commit()
    finally:
        connection.close()


def latest_info():
    """En yeni paketin bilgisi: {version, createdAt, sizeBytes}. Paket yoksa None."""
    connection = connect()
    try:
        run(connection, CREATE_TABLE)
        row = run(connection, "SELECT version, created_at, size_bytes FROM hpo_package "
                              "ORDER BY created_at DESC, version DESC LIMIT 1").fetchone()
        connection.commit()
    finally:
        connection.close()
    if row is None:
        return None
    return {"version": row[0], "createdAt": row[1], "sizeBytes": row[2]}


def latest_package():
    """En yeni paket: (sürüm, gzip'li veri). Paket yoksa None."""
    info = latest_info()
    if info is None:
        return None
    if cache["version"] != info["version"]:
        connection = connect()
        try:
            row = run(connection, "SELECT data FROM hpo_package WHERE version = ?", (info["version"],)).fetchone()
        finally:
            connection.close()
        cache["version"] = info["version"]
        cache["data"] = bytes(row[0])
    return cache["version"], cache["data"]
