import time

import anthropic
import groq
import httpx
import openai
from langchain_core.messages import AIMessage, HumanMessage

from app.agent import graph as graph_module
from tests.conftest import new_thread, read_events


def status_error(cls, status, url="https://api.example.com"):
    request = httpx.Request("POST", url)
    return cls("hidden", response=httpx.Response(status, request=request), body=None)


class FailingLLM:
    def __init__(self, error):
        self.error = error
        self.calls = 0

    def invoke(self, messages):
        self.calls += 1
        raise self.error


class AnsweringLLM:
    def __init__(self, text):
        self.text = text
        self.calls = 0

    def invoke(self, messages):
        self.calls += 1
        return AIMessage(self.text)


def use_providers(monkeypatch, *models):
    names = ["claude", "cloudflare", "groq"]
    providers = [graph_module.Provider(names[i], m, m, 3000) for i, m in enumerate(models)]
    monkeypatch.setattr(graph_module, "providers", providers)
    monkeypatch.setattr(graph_module, "skip_until", {})


def run_agent():
    return graph_module.agent({"messages": [HumanMessage("hi")]})["messages"][0]


def test_rate_limited_provider_falls_back_to_the_next(monkeypatch):
    first, second = FailingLLM(status_error(anthropic.RateLimitError, 429)), AnsweringLLM("from cloudflare")
    use_providers(monkeypatch, first, second)

    reply = run_agent()

    assert reply.content == "from cloudflare"
    assert reply.response_metadata["provider"] == "cloudflare"
    assert graph_module.skip_until["claude"] > time.time()  # bir süre denenmeyecek


def test_bad_key_or_no_credit_skips_the_provider_for_a_while(monkeypatch):
    first, second = FailingLLM(status_error(anthropic.AuthenticationError, 401)), AnsweringLLM("ok")
    use_providers(monkeypatch, first, second)

    run_agent()
    run_agent()

    assert first.calls == 1  # ikinci soruda Claude hiç denenmedi
    assert second.calls == 2


def test_connection_error_falls_back(monkeypatch):
    error = openai.APIConnectionError(request=httpx.Request("POST", "https://api.cloudflare.com"))
    use_providers(monkeypatch, FailingLLM(error), AnsweringLLM("from groq"))
    assert run_agent().response_metadata["provider"] == "cloudflare"


def test_bad_request_is_not_retried_on_another_provider(monkeypatch, client):
    first, second = FailingLLM(status_error(openai.BadRequestError, 400)), AnsweringLLM("never")
    use_providers(monkeypatch, first, second)

    events = read_events(client.post("/chat", json={"thread_id": new_thread(), "message": "hi"}))

    assert events == [("error", {"code": "BAD_RESPONSE"})]
    assert second.calls == 0


def test_when_every_provider_fails_the_last_error_is_shown(monkeypatch, client):
    use_providers(
        monkeypatch,
        FailingLLM(status_error(anthropic.InternalServerError, 500)),
        FailingLLM(status_error(groq.RateLimitError, 429)),
    )
    events = read_events(client.post("/chat", json={"thread_id": new_thread(), "message": "hi"}))
    assert events == [("error", {"code": "RATE_LIMIT"})]


def test_if_every_provider_is_waiting_they_are_still_tried(monkeypatch):
    only = AnsweringLLM("ok")
    use_providers(monkeypatch, only)
    graph_module.skip_until["claude"] = time.time() + 600
    assert run_agent().content == "ok"


CLAUDE_REPLY = AIMessage([{"type": "thinking", "thinking": "", "signature": "sig"}, {"type": "text", "text": "Cevap"}])
SEARCH_CALL = AIMessage("", tool_calls=[{"name": "web_search", "args": {"query": "q"}, "id": "c1"}])


def history_with_old_search():
    from langchain_core.messages import ToolMessage

    return [HumanMessage("Ara"), SEARCH_CALL, ToolMessage("sonuç", tool_call_id="c1"), CLAUDE_REPLY, HumanMessage("Takip")]


def test_claude_gets_history_without_old_thinking():
    claude = graph_module.Provider("claude", None, None, 100_000, append_only=True)
    sent = graph_module.messages_for(claude, history_with_old_search())[1:]
    assert sent[:3] == history_with_old_search()[:3]  # eski arama çıkarılmadı
    # Önceki turun düşünme bloğu çıkarıldı (hafıza bloğu önceki soruları değiştirebiliyor).
    assert sent[3].content == [{"type": "text", "text": "Cevap"}]


def test_claude_keeps_thinking_of_the_current_turn():
    from langchain_core.messages import ToolMessage

    call = AIMessage([{"type": "thinking", "thinking": "", "signature": "sig"}],
                     tool_calls=[{"name": "web_search", "args": {"query": "q"}, "id": "c1"}])
    history = [HumanMessage("Önceki"), CLAUDE_REPLY, HumanMessage("Ara"), call, ToolMessage("sonuç", tool_call_id="c1")]
    claude = graph_module.Provider("claude", None, None, 100_000, append_only=True)
    sent = graph_module.messages_for(claude, history)[1:]
    assert sent[1].content == [{"type": "text", "text": "Cevap"}]
    assert sent[3] is call  # araç döngüsü sürerken bu turun düşünmesi gerekli


def test_other_providers_get_plain_text_without_old_searches():
    cloudflare = graph_module.Provider("cloudflare", None, None, 16_000)
    sent = graph_module.messages_for(cloudflare, history_with_old_search())[1:]
    assert [m.content for m in sent] == ["Ara", "Cevap", "Takip"]


def test_trimmed_claude_history_loses_thinking_blocks():
    claude = graph_module.Provider("claude", None, None, 100, append_only=True)
    history = [HumanMessage("x" * 2000), CLAUDE_REPLY, HumanMessage("Takip"), CLAUDE_REPLY, HumanMessage("Son")]
    sent = graph_module.messages_for(claude, history)[1:]
    assert [m.text for m in sent] == ["Takip", "Cevap", "Son"]  # en eski mesaj kısaltmada atıldı
    assert sent[1].content == [{"type": "text", "text": "Cevap"}]  # düşünme bloğu çıkarıldı


def test_credit_error_sent_as_400_still_falls_back(monkeypatch):
    request = httpx.Request("POST", "https://api.anthropic.com")
    error = anthropic.BadRequestError(
        "Your credit balance is too low to access the Anthropic API.",
        response=httpx.Response(400, request=request),
        body=None,
    )
    first, second = FailingLLM(error), AnsweringLLM("from cloudflare")
    use_providers(monkeypatch, first, second)

    run_agent()
    run_agent()

    assert first.calls == 1  # kredi bitti: Claude 15 dakika denenmez
    assert second.calls == 2


def test_empty_answer_falls_back_to_the_next_provider(monkeypatch):
    first, second = AnsweringLLM(""), AnsweringLLM("from groq")
    use_providers(monkeypatch, first, second)
    reply = run_agent()
    assert reply.content == "from groq"
    assert first.calls == 1


def test_done_event_names_the_provider_that_answered(monkeypatch, client):
    use_providers(monkeypatch, FailingLLM(status_error(anthropic.RateLimitError, 429)), AnsweringLLM("ok"))
    events = read_events(client.post("/chat", json={"thread_id": new_thread(), "message": "hi"}))
    assert events[-1] == ("done", {"provider": "cloudflare"})


def big_table_message(rows):
    from app.agent.prompts import user_content

    table = "Source: Varbank\nColumns: 2, Total rows: %d\nGene\tClass\n" % rows + "\n".join(f"G{i}\tLOF" for i in range(rows))
    return HumanMessage(user_content("Kaç LOF var?", table))


def test_groq_gets_a_shortened_table_with_a_note():
    groq_provider = graph_module.Provider("groq", None, None, 100_000, max_table_chars=500)
    sent = graph_module.messages_for(groq_provider, [big_table_message(1000)])[1].content
    assert len(sent) < 1000
    assert "only the first" in sent and "of 1003 lines" in sent
    assert sent.endswith("Kaç LOF var?")  # soru korunur


def test_other_providers_get_the_whole_table():
    cloudflare = graph_module.Provider("cloudflare", None, None, 100_000)
    message = big_table_message(1000)
    assert graph_module.messages_for(cloudflare, [message])[1].content == message.content
