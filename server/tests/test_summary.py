import anthropic
import httpx
from langchain_core.messages import AIMessage, HumanMessage, RemoveMessage, ToolMessage

from app.agent import graph as graph_module
from app.agent.prompts import SUMMARY_HEADER, user_content
from app.config import settings
from tests.conftest import config_for, new_thread, read_events, use_fake_llm


class SummaryLLM:
    def __init__(self, text="ÖZET"):
        self.text = text
        self.seen = []

    def invoke(self, messages):
        self.seen.append(messages)
        return AIMessage(self.text)


class FailingLLM:
    def invoke(self, messages):
        request = httpx.Request("POST", "https://api.anthropic.com")
        raise anthropic.RateLimitError("hidden", response=httpx.Response(429, request=request), body=None)


def use_summarizer(monkeypatch, model, trigger=50):
    provider = graph_module.Provider("claude", model, model, 100_000, append_only=True)
    monkeypatch.setattr(graph_module, "providers", [provider])
    monkeypatch.setattr(graph_module, "skip_until", {})
    monkeypatch.setattr(settings, "claude_summary_trigger_tokens", trigger)


THINKING_REPLY = [{"type": "thinking", "thinking": "", "signature": "sig"}, {"type": "text", "text": "Cevap 3"}]


def long_history():
    table = HumanMessage(user_content("Tabloda kaç LOF var?", "Source: Varbank\nColumns: 2\nGene\tClass\nATP1A3\tLOF"), id="h1")
    return [
        table,
        AIMessage("1 LOF var. " + "uzun açıklama " * 40, id="a1"),
        HumanMessage("Hasta alternating hemiplegia tanılı.", id="h2"),
        AIMessage("", tool_calls=[{"name": "web_search", "args": {"query": "ATP1A3 AHC"}, "id": "c1"}], id="a2"),
        ToolMessage("ATP1A3 AHC ile ilişkili. " * 30, tool_call_id="c1", name="web_search", id="t1"),
        AIMessage("ATP1A3 uyumlu. " + "ayrıntı " * 40, id="a3"),
        HumanMessage("Peki kalıtım şekli?", id="h3"),
        AIMessage(THINKING_REPLY, id="a4"),
        HumanMessage("Son soru", id="h4"),
    ]


def test_short_conversation_is_not_summarized(monkeypatch):
    use_summarizer(monkeypatch, SummaryLLM(), trigger=100_000)
    assert graph_module.summarize({"messages": long_history()}) == {}


def test_old_messages_are_summarized_and_removed(monkeypatch):
    summarizer = SummaryLLM()
    use_summarizer(monkeypatch, summarizer)

    update = graph_module.summarize({"messages": long_history()})

    assert update["summary"] == "ÖZET"
    removed = [m.id for m in update["messages"] if isinstance(m, RemoveMessage)]
    # Son 2 tur (h3'ten itibaren) ve son tablo (h1) kalır; aradakiler silinir.
    assert removed == ["a1", "h2", "a2", "t1", "a3"]
    # Kalan Claude cevabının düşünme bloğu temizlenmiş kopyayla değiştirilir.
    replaced = [m for m in update["messages"] if not isinstance(m, RemoveMessage)]
    assert [m.id for m in replaced] == ["a4"]
    assert replaced[0].content == [{"type": "text", "text": "Cevap 3"}]


def test_table_rows_are_not_sent_to_the_summarizer(monkeypatch):
    summarizer = SummaryLLM()
    use_summarizer(monkeypatch, summarizer)
    history = long_history()
    # Eski bir tablo: yeni tablo gelince özetlenecek olan.
    old_table = HumanMessage(user_content("Eski soru", "Source: Varbank\nColumns: 2\nGene\tClass\nGIZLI_SATIR\tLOF"), id="h0")

    graph_module.summarize({"messages": [old_table, AIMessage("tamam " * 50, id="a0"), *history]})

    request = summarizer.seen[0][1].content
    assert "Source: Varbank" in request and "[rows omitted]" in request
    assert "GIZLI_SATIR" not in request


def test_previous_summary_is_merged(monkeypatch):
    summarizer = SummaryLLM()
    use_summarizer(monkeypatch, summarizer)
    graph_module.summarize({"messages": long_history(), "summary": "Önceki özet"})
    assert "Önceki özet" in summarizer.seen[0][1].content


def test_summary_failure_keeps_the_messages(monkeypatch):
    use_summarizer(monkeypatch, FailingLLM())
    assert graph_module.summarize({"messages": long_history()}) == {}


def test_summary_is_added_to_the_system_prompt():
    provider = graph_module.Provider("cloudflare", None, None, 16_000)
    system = graph_module.messages_for(provider, [HumanMessage("Soru")], "ÖZET")[0].content
    assert system.endswith(f"{SUMMARY_HEADER}\nÖZET")


def test_summary_happens_inside_a_real_chat(monkeypatch, client):
    monkeypatch.setattr(settings, "summary_trigger_tokens", 60)
    long_answer = "Bu bir uzun cevap. " * 30
    # 3. soruda önce özet ("ÖZET"), sonra cevap üretilir.
    use_fake_llm(monkeypatch, long_answer, long_answer, "ÖZET", "Üçüncü cevap")
    thread = new_thread()
    for text in ["Birinci soru", "İkinci soru", "Üçüncü soru"]:
        events = read_events(client.post("/chat", json={"thread_id": thread, "message": text}))

    assert "".join(d["text"] for name, d in events if name == "token") == "Üçüncü cevap"
    assert ("summary", {}) in events  # panel kullanıcıya "eski mesajlar özetlendi" der
    state = graph_module.graph.get_state(config_for(thread)).values
    assert state["summary"] == "ÖZET"
    assert [m.content for m in state["messages"]] == ["İkinci soru", long_answer, "Üçüncü soru", "Üçüncü cevap"]


def test_summarizer_is_told_that_the_latest_table_stays(monkeypatch):
    summarizer = SummaryLLM()
    use_summarizer(monkeypatch, summarizer)
    graph_module.summarize({"messages": long_history()})
    request = summarizer.seen[0][1].content
    assert "latest attached table stays available" in request
    assert "ATP1A3\tLOF" not in request  # satırlar yine gönderilmez
