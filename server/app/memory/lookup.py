# Araçların içinde "önce hafızaya bak" kontrolü. Aynı ClinVar varyantı ya da aynı web sorgusu bu sohbette
# daha önce sorulduysa dış kaynağa (NCBI, Tavily) gidilmez, hafızadaki sonuç döner.

import logging

from app.agent.prompts import WEB_CLOSE, WEB_OPEN
from app.config import settings
from app.knowledge.embed import embed_query
from app.memory import store
from app.memory.rules import FROM_MEMORY, clinvar_key, query_key

logger = logging.getLogger("agent")


def thread_of(config) -> str | None:
    return ((config or {}).get("configurable") or {}).get("thread_id")


def find(config, key: str | None, kind: str) -> list[dict]:
    thread_id = thread_of(config)
    if not settings.memory_enabled or not thread_id or not key:
        return []
    try:
        return store.by_keys(thread_id, [key], kind=kind)
    except Exception as error:
        # Hafızaya ulaşılamazsa araç normal çalışır.
        logger.warning("memory lookup failed (%s)", type(error).__name__)
        return []


def clinvar_from_memory(config, args: dict):
    # (modele giden metin, kaynaklar) ya da None
    found = find(config, clinvar_key(args), "clinvar")
    if not found:
        return None
    record = found[0]
    logger.info("memory: clinvar answered from memory")
    sources = [{"title": "ClinVar (looked up earlier in this conversation)", "url": record["source"]}] if record["source"] else []
    return f"{FROM_MEMORY} ClinVar was not queried again.\n{record['text']}", sources


def web_from_memory(config, query: str):
    found = find(config, query_key(query), "web")
    if not found:
        return None
    logger.info("memory: web search answered from memory")
    text = "\n\n".join(r["text"] for r in found[::-1])
    sources = [{"title": r["text"].split("Title:", 1)[-1].split("\n", 1)[0].strip(), "url": r["source"]} for r in found[::-1] if r["source"]]
    return f"{FROM_MEMORY} The same search was done earlier; not searched again.\n{WEB_OPEN}\n{text}\n{WEB_CLOSE}", sources


# memory_search: bu benzerliğin altındaki kayıtlar ilgisiz sayılır (2. adımdaki denemede doğru kayıtlar
# 0,63-0,88, ilgisiz sorgu 0,53 aldı).
MIN_SCORE = 0.6
MAX_RESULTS = 3


def search_memory(config, query: str):
    # Anlam araması (memory_search aracı): sorgu vektöre çevrilir, pgvector bu sohbette en yakın kayıtları bulur.
    thread_id = thread_of(config)
    if not settings.memory_enabled or not thread_id:
        return "Conversation memory is not available right now.", []
    try:
        found = store.search(thread_id, embed_query(query), MAX_RESULTS, MIN_SCORE)
    except Exception as error:
        logger.warning("memory search failed (%s)", type(error).__name__)
        return "Conversation memory is not available right now.", []
    if not found:
        return "Nothing about this was saved earlier in this conversation. Use the other tools if you need it.", []
    texts = []
    for r in found:
        texts.append(f"{WEB_OPEN}\n{r['text']}\n{WEB_CLOSE}" if r["kind"] == "web" else r["text"])
    sources = [{"title": f"Conversation memory ({r['kind']})", "url": r["source"]} for r in found if r["source"]]
    return "Found earlier in this conversation:\n\n" + "\n\n".join(texts), sources
