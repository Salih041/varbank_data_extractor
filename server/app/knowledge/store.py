# Vektörlerin saklandığı yer.
#   DATABASE_URL varsa: Neon Postgres, pgvector eklentisiyle (knowledge_chunks tablosu).
#   Yoksa: bellekte bir liste (yerel deneme ve testler). Her açılışta yeniden hazırlanır.

import numpy as np
import psycopg

from app.config import settings

CREATE = [
    "CREATE EXTENSION IF NOT EXISTS vector",
    """CREATE TABLE IF NOT EXISTS knowledge_chunks (
        id SERIAL PRIMARY KEY,
        heading TEXT NOT NULL,
        text TEXT NOT NULL,
        embedding vector({dim}) NOT NULL
    )""",
    "CREATE TABLE IF NOT EXISTS knowledge_meta (name TEXT PRIMARY KEY, value TEXT NOT NULL)",
]
# Birden fazla sunucu örneği aynı anda açılırsa tabloyu sırayla yazsınlar.
LOCK_ID = 7_310_001

memory = {"chunks": [], "vectors": None, "fingerprint": None}


def using_postgres():
    return settings.database_url is not None


def connect():
    return psycopg.connect(settings.database_url.get_secret_value(), autocommit=True)


def as_vector(values) -> str:
    # pgvector, vektörü "[0.1,0.2,...]" biçiminde metin olarak kabul eder.
    return "[" + ",".join(f"{v:.6f}" for v in values) + "]"


def stored_fingerprint() -> str | None:
    if not using_postgres():
        return memory["fingerprint"]
    with connect() as conn:
        try:
            row = conn.execute("SELECT value FROM knowledge_meta WHERE name = 'fingerprint'").fetchone()
        except psycopg.errors.UndefinedTable:
            return None
    return row[0] if row else None


def replace_all(chunks: list[dict], vectors: np.ndarray, fingerprint: str):
    if not using_postgres():
        memory.update(chunks=chunks, vectors=vectors, fingerprint=fingerprint)
        return
    with connect() as conn:
        for query in CREATE:
            conn.execute(query.format(dim=vectors.shape[1]))
        with conn.transaction():
            conn.execute("SELECT pg_advisory_xact_lock(%s)", (LOCK_ID,))
            conn.execute("DELETE FROM knowledge_chunks")
            for chunk, vector in zip(chunks, vectors):
                conn.execute(
                    "INSERT INTO knowledge_chunks (heading, text, embedding) VALUES (%s, %s, %s::vector)",
                    (chunk["heading"], chunk["text"], as_vector(vector)),
                )
            conn.execute(
                "INSERT INTO knowledge_meta (name, value) VALUES ('fingerprint', %s) "
                "ON CONFLICT (name) DO UPDATE SET value = EXCLUDED.value",
                (fingerprint,),
            )


def search(query_vector: np.ndarray, limit: int) -> list[dict]:
    # En yakın parçalar, benzerlik skoruyla (1 = aynı anlam, 0 = ilgisiz).
    if not using_postgres():
        if memory["vectors"] is None:
            return []
        scores = memory["vectors"] @ query_vector
        best = np.argsort(-scores)[:limit]
        return [{**memory["chunks"][i], "score": float(scores[i])} for i in best]
    vector = as_vector(query_vector)
    with connect() as conn:
        rows = conn.execute(
            "SELECT heading, text, 1 - (embedding <=> %s::vector) FROM knowledge_chunks "
            "ORDER BY embedding <=> %s::vector LIMIT %s",
            (vector, vector, limit),
        ).fetchall()
    return [{"heading": h, "text": t, "score": float(s)} for h, t, s in rows]
