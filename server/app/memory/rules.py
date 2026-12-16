# Hangi araç sonucunun hafızaya nasıl yazılacağı (kurallı izin listesi).
# RULES'ta olmayan araçların sonucu saklanmaz: varbank_docs_search (rehber zaten vektör deposunda),
# memory_search (zaten hafızadan geliyor). Tablolar ve modelin kendi yorumları da saklanmaz.

import logging
from datetime import date

from langchain_core.messages import AIMessage, ToolMessage

from app.agent.prompts import WEB_CLOSE, WEB_OPEN
from app.knowledge.embed import embed_documents
from app.memory import keys as keys_module
from app.memory import store

logger = logging.getLogger("agent")

# Hafızadan dönen araç sonuçları bu notla başlar; tekrar hafızaya yazılmaz.
FROM_MEMORY = "[From this conversation's memory]"
# Bu cevaplar bilgi değil hata/uyarıdır, saklanmaz.
CLINVAR_ERRORS = ("ClinVar could not be reached", "Give a ClinVar ID", "Invalid gene symbol")


def query_key(query: str) -> str:
    # Aynı web sorgusunu tanımak için: küçük harf ve tek boşluk.
    return "QUERY:" + " ".join(query.lower().split())


def clinvar_key(args: dict) -> str | None:
    # Bir ClinVar sorgusunun tam anahtarı: varyant, yoksa ClinVar numarası, yoksa konum.
    gene, protein = args.get("gene", "").strip(), args.get("protein_change", "").strip()
    if gene and protein:
        return keys_module.protein_key(gene, protein)
    if args.get("clinvar_id", "").strip():
        return f"CLINVAR:{args['clinvar_id'].strip()}"
    if args.get("chromosome", "").strip() and args.get("position", "").strip():
        return f"POS:{args['chromosome'].strip().upper().removeprefix('CHR')}:{args['position'].strip()}"
    return None


def from_clinvar(content: str, args: dict, sources: list) -> list[dict]:
    if content.startswith(CLINVAR_ERRORS):
        return []
    gene, protein = args.get("gene", "").strip(), args.get("protein_change", "").strip()
    # Metinden yalnızca tam eşleşen kayıtların ClinVar numaraları alınır; "Other ClinVar records" kısmındaki
    # başka varyantların anahtarı bu kayda verilmez (yoksa başka varyant sorulunca bu kayıt dönerdi).
    exact_part = content.split("Other ClinVar records")[0]
    found = {key for key in keys_module.from_text(exact_part) if key.startswith("CLINVAR:")}
    if gene:
        found.add(gene)
    if gene and protein:
        found.add(keys_module.protein_key(gene, protein))
    if clinvar_key(args):
        found.add(clinvar_key(args))
    label = " ".join(p for p in [gene, protein, args.get("clinvar_id", "")] if p) or "position query"
    text = f"ClinVar lookup for {label} (checked {date.today().isoformat()}):\n{content}"
    source = sources[0]["url"] if sources else ""
    return [{"kind": "clinvar", "text": text, "keys": found, "source": source, "embed": True}]


def from_web(content: str, args: dict, sources: list) -> list[dict]:
    query = args.get("query", "")
    body = content.replace(WEB_OPEN, "").replace(WEB_CLOSE, "").strip()
    items = []
    for result in body.split("\n\n"):
        result = result.strip()
        if not result.startswith("Title:"):
            continue
        url = next((line[5:].strip() for line in result.splitlines() if line.startswith("URL:")), "")
        found = set(keys_module.from_text(result)) | {query_key(query)}
        items.append({"kind": "web", "text": f"Web result for '{query}':\n{result}", "keys": found, "source": url, "embed": True})
    return items


def from_ask_user(content: str, args: dict, sources: list) -> list[dict]:
    answer = content.removeprefix("The user answered:").strip()
    question = args.get("question", "")
    found = keys_module.from_text(f"{question}\n{answer}")
    # Cevap Türkçe olabilir; İngilizce embedding modeli anlamaz. Vektörle aranmaz, her turda doğrudan verilir.
    return [{"kind": "ask_user", "text": f"Asked the user: {question}\nUser answered: {answer}", "keys": found, "source": "", "embed": False}]


RULES = {
    "clinvar_lookup": from_clinvar,
    "web_search": from_web,
    "ask_user": from_ask_user,
}


def latest_tool_results(messages):
    # Son araç adımının sonuçları ve her birini isteyen çağrının argümanları: [(ToolMessage, args)]
    for i in range(len(messages) - 1, -1, -1):
        message = messages[i]
        if isinstance(message, AIMessage) and message.tool_calls:
            args = {call["id"]: call["args"] for call in message.tool_calls}
            return [(m, args.get(m.tool_call_id, {})) for m in messages[i + 1:] if isinstance(m, ToolMessage)]
    return []


def items_for(tool_message: ToolMessage, args: dict) -> list[dict]:
    rule = RULES.get(tool_message.name)
    content = str(tool_message.content)
    if rule is None or tool_message.status == "error" or content.startswith(FROM_MEMORY):
        return []
    return rule(content, args, tool_message.artifact or [])


def remember(thread_id: str, messages) -> int:
    # Son araç adımının sonuçlarını kurallara göre hafızaya yazar. Yazılan kayıt sayısını döndürür.
    items = [item for message, args in latest_tool_results(messages) for item in items_for(message, args)]
    to_embed = [item for item in items if item["embed"]]
    vectors = embed_documents([item["text"] for item in to_embed]) if to_embed else []
    for item, vector in zip(to_embed, vectors):
        item["vector"] = vector
    saved = 0
    for item in items:
        saved += store.add(thread_id, item["kind"], item["text"], item["keys"], item["source"], item.get("vector"))
    return saved
