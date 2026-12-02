# Varbank bilgi kaynağı (RAG): bilgi dosyası parçalara bölünür, parçalar vektöre çevrilip saklanır,
# varbank_docs_search aracı soruya en yakın parçaları getirir.
#   Hazırlık: sunucu açılırken arka planda. Dosya ya da model değişmemişse (parmak izi aynı) atlanır.
#   Arama: sorgu aynı modelle vektöre çevrilir, en yakın parçalar döner.

import logging
import threading

from app.config import settings
from app.knowledge import chunks as chunks_module
from app.knowledge import embed, store

logger = logging.getLogger("agent")

# Bu benzerliğin altındaki parçalar ilgisiz sayılır (arama eval'iyle seçildi).
MIN_SCORE = 0.55

status = {"ready": False, "error": None}


def prepare():
    chunks = chunks_module.load_chunks()
    fingerprint = chunks_module.fingerprint(chunks, settings.embedding_model)
    if store.stored_fingerprint() == fingerprint:
        logger.info("knowledge: %d chunks already indexed", len(chunks))
    else:
        vectors = embed.embed_documents([chunks_module.embedding_text(c) for c in chunks])
        store.replace_all(chunks, vectors, fingerprint)
        logger.info("knowledge: indexed %d chunks", len(chunks))
    embed.get_model()  # aramalar için model bellekte hazır olsun
    status.update(ready=True, error=None)


def prepare_safely():
    # Hata sunucuyu durdurmaz: yalnızca araç "şu an kullanılamıyor" der.
    try:
        prepare()
    except Exception as error:
        status.update(ready=False, error=type(error).__name__)
        logger.exception("knowledge: preparation failed")


def prepare_in_background():
    threading.Thread(target=prepare_safely, daemon=True).start()


def search(query: str, limit: int = 3) -> list[dict] | None:
    # None: bilgi kaynağı hazır değil. Boş liste: ilgili parça yok.
    if not status["ready"]:
        return None
    results = store.search(embed.embed_query(query), limit)
    return [r for r in results if r["score"] >= MIN_SCORE]
