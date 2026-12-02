# Agent grafiği:
#
#   START -> summarize -> agent --(araç istedi mi?)--> tools -> agent -> ... -> END
#                               \--(istemedi)-------> END

import logging
import time
from dataclasses import dataclass

from langchain_core.messages import AIMessage, HumanMessage, RemoveMessage, SystemMessage, ToolMessage, trim_messages
from langchain_core.messages.utils import count_tokens_approximately
from langgraph.graph import END, START, MessagesState, StateGraph
from langgraph.prebuilt import ToolNode, tools_condition

from app import usage as usage_log
from app.agent.llm import build, history_limit, provider_names
from app.agent.prompts import DATA_CLOSE, DATA_OPEN, SUMMARY_HEADER, SUMMARY_PROMPT, SYSTEM_PROMPT
from app.agent.tools import ask_user, clinvar_lookup, varbank_docs_search, web_search
from app.checkpoint import checkpointer
from app.config import settings
from app.errors import cooldown_seconds, should_fall_back

logger = logging.getLogger(__name__)

# Groq'a gönderilecek tablo eki en fazla bu kadar karakter olur. Groq dakikada 8.000 token kabul ediyor ve
# max_tokens (2048) da buna sayılıyor; sayısal tablolarda karakter başına token yüksek (25.000 karakter ≈ 34.000 token).
GROQ_MAX_TABLE_CHARS = 6_000

# Bir soru için en fazla bu kadar web araması yapılır.
MAX_SEARCHES_PER_TURN = 3
# Bir soru için en fazla bu kadar ClinVar sorgusu yapılır.
MAX_CLINVAR_PER_TURN = 5
# Bir soru için en fazla bu kadar Varbank rehberi araması yapılır.
MAX_DOCS_PER_TURN = 3

tools = [web_search, clinvar_lookup, varbank_docs_search, ask_user]

# Özetlemede son bu kadar soru-cevap turu olduğu gibi kalır.
SUMMARY_KEEP_TURNS = 2
# Özetleyiciye gönderilecek eski konuşma metninin üst sınırı (karakter).
MAX_TRANSCRIPT_CHARS = 40_000


class State(MessagesState):
    # Özetlenip silinen eski mesajların özeti (boşsa henüz özet yok).
    summary: str


@dataclass
class Provider:
    name: str
    with_tools: object  # araçları bağlanmış model
    # Araç bağlanmamış model: araç çağıramaz, elindeki bilgiyle cevap vermek zorundadır.
    # (Groq'ta tool_choice="none" güvenilir değil: model yine araç çağırmaya çalışıp hata alıyor.)
    answer_only: object
    max_history_tokens: int
    # Claude'un düşünme blokları sohbete bağlı: geçmişten mesaj çıkarılırsa API 400 hatası verir.
    # Bu yüzden Claude'a geçmiş değiştirilmeden (yalnızca sona ekleyerek) gönderilir.
    append_only: bool = False
    # Tablo eki için üst sınır (karakter). None: sınır yok. Groq'un dakikalık 8K token sınırı
    # büyük tabloları kaldırmadığı için Groq'a giderken tablo kısaltılır.
    max_table_chars: int | None = None


def make_provider(name: str) -> Provider:
    model = build(name)
    # bind_tools: modele "bu araçları kullanabilirsin" der (adlarını ve açıklamalarını gönderir).
    return Provider(
        name,
        model.bind_tools(tools),
        model,
        history_limit(name),
        append_only=name == "claude",
        max_table_chars=GROQ_MAX_TABLE_CHARS if name == "groq" else None,
    )


providers = [make_provider(name) for name in provider_names()]
logger.info("Model sağlayıcıları (sırasıyla): %s", ", ".join(p.name for p in providers))

# Hata veren sağlayıcının hangi zamana kadar atlanacağı: {ad: time.time() cinsinden zaman}
skip_until: dict[str, float] = {}

SEARCH_LIMIT_NOTE = (
    "Search limit reached: answer now using only the information above. Do not call any tools."
)


def searches_this_turn(messages, tool_name: str = "web_search") -> int:
    # Son kullanıcı mesajından bu yana bu araç kaç kez kullanıldı?
    count = 0
    for message in reversed(messages):
        if isinstance(message, HumanMessage):
            break
        if isinstance(message, ToolMessage) and message.name == tool_name:
            count += 1
    return count


def tool_limit_reached(messages) -> bool:
    # Model bir soru için durmadan araç çağıramasın: sınır dolunca cevap yazmak zorunda kalır.
    return (
        searches_this_turn(messages, "web_search") >= MAX_SEARCHES_PER_TURN
        or searches_this_turn(messages, "clinvar_lookup") >= MAX_CLINVAR_PER_TURN
        or searches_this_turn(messages, "varbank_docs_search") >= MAX_DOCS_PER_TURN
    )


def without_old_searches(messages):
    # Önceki sorulardaki web ve Varbank rehberi aramalarını (arama isteği + sonuçları) çıkarır. O soruların cevapları
    # zaten bulunanları özetliyor; ham sonuçları her turda yeniden göndermek token israfı olur.
    # Bu turdaki aramalar ve kullanıcıya sorulan sorular (ask_user) her zaman kalır.
    last_human = max(i for i, m in enumerate(messages) if isinstance(m, HumanMessage))
    dropped_calls = set()
    kept = []
    for i, m in enumerate(messages):
        if i < last_human and isinstance(m, AIMessage) and m.tool_calls:
            if all(call["name"] in ("web_search", "varbank_docs_search") for call in m.tool_calls):
                dropped_calls.update(call["id"] for call in m.tool_calls)
                continue
        if isinstance(m, ToolMessage) and m.tool_call_id in dropped_calls:
            continue
        kept.append(m)
    return kept


def latest_table_message(messages):
    # Tablo eki taşıyan en son kullanıcı mesajı (yoksa None).
    for message in reversed(messages):
        if isinstance(message, HumanMessage) and DATA_OPEN in message.content:
            return message
    return None


def trim_history(history, max_tokens):
    # Konuşma uzadıkça en eski mesajlar atılır; en yeniler sınıra sığdığı kadar kalır.
    trimmed = trim_messages(
        history,
        max_tokens=max_tokens,
        token_counter=count_tokens_approximately,
        strategy="last",
        start_on="human",
    )
    if not trimmed:
        # Son soru tek başına sınırdan büyük: yine de gönderilir (en fazla Groq "çok büyük" der).
        last_human = max(i for i, m in enumerate(history) if isinstance(m, HumanMessage))
        trimmed = history[last_human:]
    return trimmed


def without_thinking(messages):
    # Claude'un cevaplarındaki düşünme bloklarını çıkarır (metin ve araç çağrıları kalır).
    cleaned = []
    for m in messages:
        if isinstance(m, AIMessage) and isinstance(m.content, list):
            blocks = [b for b in m.content if not (isinstance(b, dict) and b.get("type") in ("thinking", "redacted_thinking"))]
            m = m.model_copy(update={"content": blocks})
        cleaned.append(m)
    return cleaned


def as_plain_text(messages):
    # Claude'un cevapları parça listesi (düşünme, metin, araç çağrısı) olarak saklanır. Diğer
    # sağlayıcılar düz metin bekliyor; araç çağrıları zaten ayrıca (tool_calls) gönderiliyor.
    return [
        m.model_copy(update={"content": m.text}) if isinstance(m, AIMessage) and isinstance(m.content, list) else m
        for m in messages
    ]


def shorten_table(message, max_chars: int):
    # Tablo eki sınırdan büyükse baştaki satırlar kalır, sona modele yönelik bir not eklenir.
    content = message.content
    start = content.index(DATA_OPEN) + len(DATA_OPEN)
    end = content.index(DATA_CLOSE)
    lines = content[start:end].strip("\n").split("\n")
    if sum(len(line) + 1 for line in lines) <= max_chars:
        return message
    kept, size = [], 0
    for line in lines:
        if size + len(line) + 1 > max_chars:
            break
        kept.append(line)
        size += len(line) + 1
    note = (
        f"[Note: the AI service answering now has a smaller limit, so only the first {len(kept)} of "
        f"{len(lines)} lines of this table were sent. Tell the user the answer is based on part of the table.]"
    )
    shortened = content[:start] + "\n" + "\n".join(kept) + "\n" + note + "\n" + content[end:]
    return message.model_copy(update={"content": shortened})


def messages_for(provider: Provider, all_messages, summary: str = ""):
    # Claude'a eski web aramaları da gider (çıkarmak geçmişi değiştirmek olur); diğerlerinde
    # token tasarrufu için çıkarılır.
    history = all_messages if provider.append_only else without_old_searches(all_messages)
    trimmed = trim_history(history, provider.max_history_tokens)

    # Tablo eki büyük olduğu için kısaltmada ilk atılan mesaj o olur ve model takip sorularında
    # tabloyu görmez. Bu yüzden son tablo mesajı, sınırın dışında kalsa da başa eklenir.
    table = latest_table_message(history)
    if table is not None and table not in trimmed:
        trimmed = [table] + trimmed

    if provider.append_only:
        # Geçmiş sınırı aşıp kısaltıldıysa düşünme blokları geçersiz olur; çıkarılınca model
        # eski düşüncelerini görmeden cevap verir ama istek hata vermez.
        if len(trimmed) != len(history) or trimmed[0] is not history[0]:
            trimmed = without_thinking(trimmed)
    else:
        trimmed = as_plain_text(trimmed)
    if provider.max_table_chars:
        trimmed = [
            shorten_table(m, provider.max_table_chars) if isinstance(m, HumanMessage) and DATA_OPEN in m.content else m
            for m in trimmed
        ]

    system = SYSTEM_PROMPT + (f"\n\n{SUMMARY_HEADER}\n{summary}" if summary else "")
    return [SystemMessage(system)] + trimmed


def log_usage(name: str, reply, purpose: str) -> None:
    # Maliyeti ölçmek için her cevabın token sayıları loglanır (içerik loglanmaz).
    usage = reply.usage_metadata or {}
    details = usage.get("input_token_details") or {}
    logger.info(
        "%s by %s: input=%s output=%s cache_read=%s cache_write=%s",
        purpose,
        name,
        usage.get("input_tokens"),
        usage.get("output_tokens"),
        details.get("cache_read", 0),
        details.get("cache_creation", 0),
    )
    if usage:
        usage_log.record(name, usage)


def providers_to_try():
    # Bekleme süresindekiler atlanır. Hepsi bekliyorsa yine de hepsi denenir: hiç denememekten iyidir.
    now = time.time()
    ready = [p for p in providers if skip_until.get(p.name, 0) <= now]
    return ready or providers


def invoke_with_fallback(build_messages, use_tools: bool, purpose: str = "answered"):
    # Sağlayıcılar sırayla denenir: biri kota, kredi, anahtar ya da bağlantı hatası verirse sıradakine geçilir.
    # build_messages(provider): o sağlayıcıya gönderilecek mesaj listesi.
    last_error = None
    empty_reply = None
    for provider in providers_to_try():
        model = provider.with_tools if use_tools else provider.answer_only
        try:
            reply = model.invoke(build_messages(provider))
        except Exception as error:
            if not should_fall_back(error):
                raise
            # Logda yalnızca hatanın türü yazılır, mesajı yazılmaz (anahtar/veri içerebilir).
            logger.warning("%s failed (%s), trying next provider", provider.name, type(error).__name__)
            seconds = cooldown_seconds(error)
            if seconds:
                skip_until[provider.name] = time.time() + seconds
            last_error = error
            continue

        log_usage(provider.name, reply, purpose)
        # Cevabı hangi sağlayıcının verdiği mesajın üzerine yazılır; main.py bunu eklentiye bildirir.
        reply.response_metadata["provider"] = provider.name
        if not reply.text and not reply.tool_calls:
            # Model cevap yazmadan bitti (ör. çıktı sınırı düşünmeyle doldu): sıradaki denenir.
            logger.warning("%s returned an empty answer, trying next provider", provider.name)
            empty_reply = reply
            continue
        return reply

    # Hiçbiri cevap yazamadı: boş cevap da yoksa son hata kullanıcıya gösterilir.
    if empty_reply is not None:
        return empty_reply
    raise last_error


def agent(state: State):
    history = state["messages"]
    summary = state.get("summary", "")
    # Arama hakkı bittiyse model durmadan aramaya devam edemez, cevap yazmak zorunda kalır.
    if tool_limit_reached(history):
        note = [SystemMessage(SEARCH_LIMIT_NOTE)]
        reply = invoke_with_fallback(lambda p: messages_for(p, history, summary) + note, use_tools=False)
    else:
        reply = invoke_with_fallback(lambda p: messages_for(p, history, summary), use_tools=True)
    return {"messages": [reply]}


def table_header(lines: list[str]) -> list[str]:
    # Eklentinin tablo başlığı: "Source", varsa hastanın HPO terimleri, "Columns" ve sütun adları.
    # Hasta terimleri özette kalsın diye "Columns" satırından sonraki sütun adlarına kadar alınır.
    for i, line in enumerate(lines):
        if line.startswith("Columns:"):
            return lines[: i + 2]
    return lines[:3]


def transcript(messages) -> str:
    # Özetlenecek mesajları düz metne çevirir. Tablolardan yalnızca başlık satırları alınır, satırlar alınmaz.
    lines = []
    for m in messages:
        if isinstance(m, HumanMessage):
            text = m.content
            if DATA_OPEN in text:
                table = text[text.index(DATA_OPEN) + len(DATA_OPEN):text.index(DATA_CLOSE)].strip("\n")
                header = "\n".join(table_header(table.split("\n")))
                question = text[text.index(DATA_CLOSE) + len(DATA_CLOSE):].strip()
                text = f"[attached table]\n{header}\n[rows omitted]\n{question}"
            lines.append(f"User: {text}")
        elif isinstance(m, AIMessage):
            if m.text:
                lines.append(f"Assistant: {m.text}")
            for call in m.tool_calls:
                lines.append(f"Assistant used {call['name']}: {call['args']}")
        elif isinstance(m, ToolMessage):
            lines.append(f"Tool result ({m.name}): {str(m.content)[:1500]}")
    # Çok uzunsa en yeni kısım kalır.
    return "\n\n".join(lines)[-MAX_TRANSCRIPT_CHARS:]


def summarize(state: State):
    # Sohbet uzadıysa, son birkaç tur ve son tablo dışındaki eski mesajlar özetlenip silinir.
    # Yalnızca yeni bir soru geldiğinde çalışır (araç döngüsünün ortasında değil).
    messages = state["messages"]
    if not isinstance(messages[-1], HumanMessage):
        return {}
    table = latest_table_message(messages)
    if count_tokens_approximately([m for m in messages if m is not table]) <= settings.summary_trigger_tokens:
        return {}
    human_positions = [i for i, m in enumerate(messages) if isinstance(m, HumanMessage)]
    if len(human_positions) <= SUMMARY_KEEP_TURNS:
        return {}
    cut = human_positions[-SUMMARY_KEEP_TURNS]
    old = [m for m in messages[:cut] if m is not table]

    previous = state.get("summary", "")
    request = f"Previous summary:\n{previous or '(none)'}\n\nMessages to summarize:\n{transcript(old)}"
    if table is not None and table in messages[:cut]:
        # Son tablo silinmez ve modelde kalır; özet onu "eklenmedi" sanmasın diye başlığı gösterilir.
        request += f"\n\nThe latest attached table stays available in full; do not summarize its rows:\n{transcript([table])}"
    try:
        reply = invoke_with_fallback(
            lambda p: [SystemMessage(SUMMARY_PROMPT), HumanMessage(request)], use_tools=False, purpose="summarized"
        )
    except Exception as error:
        # Özet yazılamazsa sohbet bozulmaz: eski davranış (kırpma) devam eder.
        logger.warning("summary failed (%s), keeping messages", type(error).__name__)
        return {}
    if not reply.text.strip():
        return {}

    removed = [RemoveMessage(id=m.id) for m in old]
    # Geçmiş değiştiği için kalan Claude cevaplarındaki düşünme blokları geçersiz olur; aynı id ile
    # yazılan temizlenmiş kopya eskisinin yerine geçer.
    kept = messages[cut:]
    cleaned = [new for orig, new in zip(kept, without_thinking(kept)) if new is not orig]
    return {"summary": reply.text.strip(), "messages": removed + cleaned}


builder = StateGraph(State)
builder.add_node("summarize", summarize)
builder.add_node("agent", agent)
builder.add_node("tools", ToolNode(tools))

builder.add_edge(START, "summarize")
builder.add_edge("summarize", "agent")
# Cevapta araç çağrısı varsa "tools" düğümüne, yoksa END'e gider.
builder.add_conditional_edges("agent", tools_condition)
builder.add_edge("tools", "agent")

# Checkpointer (app/checkpoint.py): her adımdan sonra defterin (state) bir kopyasını veritabanına yazar.
# Aynı thread_id ile gelen sonraki istek, defteri kaldığı yerden açar.

graph = builder.compile(checkpointer=checkpointer)
