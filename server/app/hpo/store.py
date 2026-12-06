# HPO paketlerinin saklandığı yer: gen düzeyi hpo_package, hastalık düzeyi hpo_disease_package tablosu.
#   DATABASE_URL varsa: Neon (Postgres), konuşmaların saklandığı veritabanının aynısı.
#   Yoksa: hpo.db adlı SQLite dosyası (yerel deneme ve testler).
# Yalnızca son iki sürüm tutulur.

import sqlite3
from datetime import datetime, timezone

import psycopg

from app.config import settings

KEEP_VERSIONS = 2

GENE_TABLE = "hpo_package"
DISEASE_TABLE = "hpo_disease_package"

CREATE_TABLE = """
CREATE TABLE IF NOT EXISTS {table} (
    version TEXT PRIMARY KEY,
    created_at TEXT NOT NULL,
    size_bytes INTEGER NOT NULL,
    data BYTEA NOT NULL
)
"""

# Sunucu paketi her indirmede veritabanından tekrar çekmesin diye son paket bellekte tutulur.
# Anahtar tablo adı: {tablo: (sürüm, veri)}
cache = {}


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


def save_package(version, data, table=GENE_TABLE):
    created_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    connection = connect()
    try:
        run(connection, CREATE_TABLE.format(table=table))
        run(connection, f"DELETE FROM {table} WHERE version = ?", (version,))
        run(connection, f"INSERT INTO {table} (version, created_at, size_bytes, data) VALUES (?, ?, ?, ?)",
            (version, created_at, len(data), data))
        # En yeni iki sürüm dışındakiler silinir.
        rows = run(connection, f"SELECT version FROM {table} ORDER BY created_at DESC, version DESC").fetchall()
        for row in rows[KEEP_VERSIONS:]:
            run(connection, f"DELETE FROM {table} WHERE version = ?", (row[0],))
        connection.commit()
    finally:
        connection.close()


def latest_info(table=GENE_TABLE):
    """En yeni paketin bilgisi: {version, createdAt, sizeBytes}. Paket yoksa None."""
    connection = connect()
    try:
        run(connection, CREATE_TABLE.format(table=table))
        row = run(connection, f"SELECT version, created_at, size_bytes FROM {table} "
                              "ORDER BY created_at DESC, version DESC LIMIT 1").fetchone()
        connection.commit()
    finally:
        connection.close()
    if row is None:
        return None
    return {"version": row[0], "createdAt": row[1], "sizeBytes": row[2]}


def latest_package(table=GENE_TABLE):
    """En yeni paket: (sürüm, gzip'li veri). Paket yoksa None."""
    info = latest_info(table)
    if info is None:
        return None
    cached = cache.get(table)
    if cached is None or cached[0] != info["version"]:
        connection = connect()
        try:
            row = run(connection, f"SELECT data FROM {table} WHERE version = ?", (info["version"],)).fetchone()
        finally:
            connection.close()
        cache[table] = (info["version"], bytes(row[0]))
    return cache[table]
