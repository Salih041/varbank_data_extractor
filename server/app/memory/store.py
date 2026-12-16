# Sohbet hafızasının saklandığı vektör veritabanı (chat_memory tablosu). Her kayıt tek bir sohbete (thread_id) aittir.
#   DATABASE_URL varsa: Neon Postgres, pgvector eklentisiyle. Anlam araması veritabanında yapılır
#     (embedding <=> sorgu: kosinüs uzaklığı), anahtar araması Postgres dizisiyle (keys && [...]).
#   Yoksa: memory.db adlı SQLite dosyası (yerel deneme ve testler). SQLite'ta vektör araması olmadığı için
#     aynı hesap Python'da yapılır. Varbank rehberinin deposu (app/knowledge/store.py) da aynı şekilde çalışıyor.

import json
import sqlite3
import threading
from datetime import datetime, timezone

import numpy as np
import psycopg

from app.config import settings

# Embedding modelinin (bge-small-en-v1.5) vektör uzunluğu.
DIM = 384

POSTGRES_CREATE = [
    "CREATE EXTENSION IF NOT EXISTS vector",
    f"""CREATE TABLE IF NOT EXISTS chat_memory (
        id SERIAL PRIMARY KEY,
        thread_id TEXT NOT NULL,
        kind TEXT NOT NULL,
        keys TEXT[] NOT NULL,
        text TEXT NOT NULL,
        source TEXT NOT NULL,
        embedding vector({DIM}),
        created_at TIMESTAMPTZ NOT NULL DEFAULT now()
    )""",
    "CREATE INDEX IF NOT EXISTS chat_memory_thread ON chat_memory (thread_id)",
]
SQLITE_CREATE = [
    """CREATE TABLE IF NOT EXISTS chat_memory (
        id INTEGER PRIMARY KEY,
        thread_id TEXT NOT NULL,
        kind TEXT NOT NULL,
        keys TEXT NOT NULL,
        text TEXT NOT NULL,
        source TEXT NOT NULL,
        embedding BLOB,
        created_at TEXT NOT NULL
    )""",
    "CREATE INDEX IF NOT EXISTS chat_memory_thread ON chat_memory (thread_id)",
]

# SQLite bağlantısı tek ve kalıcıdır (":memory:" testlerde her bağlantıda boş bir veritabanı açardı).
sqlite = {"connection": None}
postgres = {"ready": False}
lock = threading.Lock()


def using_postgres():
    return settings.database_url is not None


def pg_execute(query, params=(), fetch=False):
    with psycopg.connect(settings.database_url.get_secret_value(), autocommit=True) as conn:
        if not postgres["ready"]:
            for create in POSTGRES_CREATE:
                conn.execute(create)
            postgres["ready"] = True
        cursor = conn.execute(query, params)
        return cursor.fetchall() if fetch else None


def sqlite_execute(query, params=(), fetch=False):
    with lock:
        if sqlite["connection"] is None:
            conn = sqlite3.connect(settings.memory_db, check_same_thread=False)
            for create in SQLITE_CREATE:
                conn.execute(create)
            sqlite["connection"] = conn
        conn = sqlite["connection"]
        rows = conn.execute(query, params).fetchall()
        conn.commit()
        return rows if fetch else None


def as_vector(values) -> str:
    # pgvector, vektörü "[0.1,0.2,...]" biçiminde metin olarak kabul eder.
    return "[" + ",".join(f"{v:.6f}" for v in values) + "]"


def normalize_keys(keys) -> list[str]:
    # Anahtarlar büyük harfe çevrilir: "atp1a3" ile "ATP1A3" aynı anahtardır.
    return sorted({key.strip().upper() for key in keys if key and key.strip()})


def add(thread_id: str, kind: str, text: str, keys=(), source: str = "", vector=None) -> bool:
    # Aynı sohbette aynı türde aynı metin zaten varsa tekrar yazılmaz. Yazıldıysa True döner.
    keys = normalize_keys(keys)
    if using_postgres():
        if pg_execute("SELECT 1 FROM chat_memory WHERE thread_id = %s AND kind = %s AND text = %s",
                      (thread_id, kind, text), fetch=True):
            return False
        pg_execute(
            "INSERT INTO chat_memory (thread_id, kind, keys, text, source, embedding) VALUES (%s, %s, %s, %s, %s, %s::vector)",
            (thread_id, kind, keys, text, source, None if vector is None else as_vector(vector)),
        )
        return True
    if sqlite_execute("SELECT 1 FROM chat_memory WHERE thread_id = ? AND kind = ? AND text = ?",
                      (thread_id, kind, text), fetch=True):
        return False
    embedding = None if vector is None else np.asarray(vector, dtype=np.float32).tobytes()
    sqlite_execute(
        "INSERT INTO chat_memory (thread_id, kind, keys, text, source, embedding, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
        (thread_id, kind, json.dumps(keys), text, source, embedding, datetime.now(timezone.utc).isoformat()),
    )
    return True


def as_record(kind, keys, text, source, created_at, score=None) -> dict:
    record = {"kind": kind, "keys": list(keys), "text": text, "source": source, "created_at": str(created_at)}
    if score is not None:
        record["score"] = float(score)
    return record


def sqlite_rows(thread_id: str):
    # Yerelde (SQLite) sohbetin bütün kayıtları, eskiden yeniye.
    return sqlite_execute(
        "SELECT kind, keys, text, source, created_at, embedding FROM chat_memory WHERE thread_id = ? ORDER BY id",
        (thread_id,),
        fetch=True,
    )


def records(thread_id: str) -> list[dict]:
    # Sohbetin bütün kayıtları, eskiden yeniye.
    if using_postgres():
        rows = pg_execute(
            "SELECT kind, keys, text, source, created_at FROM chat_memory WHERE thread_id = %s ORDER BY id",
            (thread_id,),
            fetch=True,
        )
        return [as_record(*row) for row in rows]
    return [as_record(kind, json.loads(keys), text, source, created_at) for kind, keys, text, source, created_at, _ in sqlite_rows(thread_id)]


def by_keys(thread_id: str, keys, kind: str | None = None) -> list[dict]:
    # Verilen anahtarlardan en az birini taşıyan kayıtlar, yeniden eskiye. Kodlar birebir eşleşmeli.
    wanted = normalize_keys(keys)
    if not wanted:
        return []
    if using_postgres():
        query = "SELECT kind, keys, text, source, created_at FROM chat_memory WHERE thread_id = %s AND keys && %s"
        params = [thread_id, wanted]
        if kind:
            query += " AND kind = %s"
            params.append(kind)
        rows = pg_execute(query + " ORDER BY id DESC", params, fetch=True)
        return [as_record(*row) for row in rows]
    found = [r for r in records(thread_id) if set(wanted) & set(r["keys"]) and (kind is None or r["kind"] == kind)]
    return found[::-1]


def latest(thread_id: str, kind: str, limit: int) -> list[dict]:
    # Bir türün en yeni kayıtları, eskiden yeniye (ör. son birkaç ask_user cevabı).
    if using_postgres():
        rows = pg_execute(
            "SELECT kind, keys, text, source, created_at FROM chat_memory WHERE thread_id = %s AND kind = %s "
            "ORDER BY id DESC LIMIT %s",
            (thread_id, kind, limit),
            fetch=True,
        )
        return [as_record(*row) for row in rows][::-1]
    return [r for r in records(thread_id) if r["kind"] == kind][-limit:]


def search(thread_id: str, query_vector, limit: int, min_score: float) -> list[dict]:
    # Anlamca en yakın kayıtlar ve benzerlik skoru (1 = aynı anlam). Eşiğin altındakiler atılır.
    if using_postgres():
        vector = as_vector(query_vector)
        rows = pg_execute(
            "SELECT kind, keys, text, source, created_at, 1 - (embedding <=> %s::vector) FROM chat_memory "
            "WHERE thread_id = %s AND embedding IS NOT NULL ORDER BY embedding <=> %s::vector LIMIT %s",
            (vector, thread_id, vector, limit),
            fetch=True,
        )
        found = [as_record(*row) for row in rows]
    else:
        # Vektörler uzunluğu 1 olacak şekilde saklandığı için düz çarpım kosinüs benzerliğidir.
        found = [
            as_record(kind, json.loads(keys), text, source, created_at,
                      np.frombuffer(embedding, dtype=np.float32) @ query_vector)
            for kind, keys, text, source, created_at, embedding in sqlite_rows(thread_id)
            if embedding is not None
        ]
        found = sorted(found, key=lambda r: -r["score"])[:limit]
    return [r for r in found if r["score"] >= min_score]


def delete_thread(thread_id: str) -> None:
    if using_postgres():
        pg_execute("DELETE FROM chat_memory WHERE thread_id = %s", (thread_id,))
    else:
        sqlite_execute("DELETE FROM chat_memory WHERE thread_id = ?", (thread_id,))
