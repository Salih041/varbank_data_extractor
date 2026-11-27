# Agent grafiği:
#
#   START -> agent --(araç istedi mi?)--> tools -> agent -> ... -> END
#                  \--(istemedi)-------> END

import logging
import time
from dataclasses import dataclass

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage, trim_messages
from langchain_core.messages.utils import count_tokens_approximately
from langgraph.graph import END, START, MessagesState, StateGraph
from langgraph.prebuilt import ToolNode, tools_condition

from app.agent.llm import build, history_limit, provider_names
from app.agent.prompts import DATA_OPEN, SYSTEM_PROMPT
from app.agent.tools import ask_user, web_search
from app.checkpoint import checkpointer
from app.errors import cooldown_seconds, should_fall_back

logger = logging.getLogger(__name__)

# Bir soru için en fazla bu kadar web araması yapılır.
MAX_SEARCHES_PER_TURN = 3

tools = [web_search, ask_user]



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


def make_provider(name: str) -> Provider:
    model = build(name)
    # bind_tools: modele "bu araçları kullanabilirsin" der (adlarını ve açıklamalarını gönderir).
    return Provider(name, model.bind_tools(tools), model, history_limit(name), append_only=name == "claude")


providers = [make_provider(name) for name in provider_names()]
logger.info("Model sağlayıcıları (sırasıyla): %s", ", ".join(p.name for p in providers))

# Hata veren sağlayıcının hangi zamana kadar atlanacağı: {ad: time.time() cinsinden zaman}
skip_until: dict[str, float] = {}

SEARCH_LIMIT_NOTE = (
    "Search limit reached: answer now using only the information above. Do not call any tools."
)


def searches_this_turn(messages) -> int:
    # Son kullanıcı mesajından bu yana kaç web araması yapıldı?
    count = 0
    for message in reversed(messages):
        if isinstance(message, HumanMessage):
            break
        if isinstance(message, ToolMessage) and message.name == "web_search":
            count += 1
    return count


def without_old_searches(messages):
    # Önceki sorulardaki web aramalarını (arama isteği + sonuçları) çıkarır. O soruların cevapları
    # zaten bulunanları özetliyor; ham sonuçları her turda yeniden göndermek token israfı olur.
    # Bu turdaki aramalar ve kullanıcıya sorulan sorular (ask_user) her zaman kalır.
    last_human = max(i for i, m in enumerate(messages) if isinstance(m, HumanMessage))
    dropped_calls = set()
    kept = []
    for i, m in enumerate(messages):
        if i < last_human and isinstance(m, AIMessage) and m.tool_calls:
            if all(call["name"] == "web_search" for call in m.tool_calls):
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


def messages_for(provider: Provider, all_messages):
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

    return [SystemMessage(SYSTEM_PROMPT)] + trimmed


def log_usage(name: str, reply) -> None:
    # Maliyeti ölçmek için her cevabın token sayıları loglanır (içerik loglanmaz).
    usage = reply.usage_metadata or {}
    details = usage.get("input_token_details") or {}
    logger.info(
        "answered by %s: input=%s output=%s cache_read=%s cache_write=%s",
        name,
        usage.get("input_tokens"),
        usage.get("output_tokens"),
        details.get("cache_read", 0),
        details.get("cache_creation", 0),
    )


def providers_to_try():
    # Bekleme süresindekiler atlanır. Hepsi bekliyorsa yine de hepsi denenir: hiç denememekten iyidir.
    now = time.time()
    ready = [p for p in providers if skip_until.get(p.name, 0) <= now]
    return ready or providers


def agent(state: MessagesState):
    history = state["messages"]
    # Arama hakkı bittiyse model durmadan aramaya devam edemez, cevap yazmak zorunda kalır.
    search_limit_reached = searches_this_turn(state["messages"]) >= MAX_SEARCHES_PER_TURN

    # Sağlayıcılar sırayla denenir: biri kota, kredi, anahtar ya da bağlantı hatası verirse sıradakine geçilir.
    last_error = None
    empty_reply = None
    for provider in providers_to_try():
        messages = messages_for(provider, history)
        try:
            if search_limit_reached:
                reply = provider.answer_only.invoke(messages + [SystemMessage(SEARCH_LIMIT_NOTE)])
            else:
                reply = provider.with_tools.invoke(messages)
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

        log_usage(provider.name, reply)
        # Cevabı hangi sağlayıcının verdiği mesajın üzerine yazılır; main.py bunu eklentiye bildirir.
        reply.response_metadata["provider"] = provider.name
        if not reply.text and not reply.tool_calls:
            # Model cevap yazmadan bitti (ör. çıktı sınırı düşünmeyle doldu): sıradaki denenir.
            logger.warning("%s returned an empty answer, trying next provider", provider.name)
            empty_reply = reply
            continue
        return {"messages": [reply]}

    # Hiçbiri cevap yazamadı: boş cevap da yoksa son hata kullanıcıya gösterilir.
    if empty_reply is not None:
        return {"messages": [empty_reply]}
    raise last_error


builder = StateGraph(MessagesState)
builder.add_node("agent", agent)
builder.add_node("tools", ToolNode(tools))

builder.add_edge(START, "agent")
# Cevapta araç çağrısı varsa "tools" düğümüne, yoksa END'e gider.
builder.add_conditional_edges("agent", tools_condition)
builder.add_edge("tools", "agent")

# Checkpointer (app/checkpoint.py): her adımdan sonra defterin (state) bir kopyasını veritabanına yazar.
# Aynı thread_id ile gelen sonraki istek, defteri kaldığı yerden açar.

graph = builder.compile(checkpointer=checkpointer)
