import pytest

from app.agent.llm import build, history_limit, provider_names, summary_trigger
from app.config import Settings


def make_settings(**values):
    return Settings(_env_file=None, tavily_api_key="tvly-x", access_key="test-access-key-123", **values)


def test_default_order_does_not_use_claude():
    s = make_settings(anthropic_api_key="sk-ant-FAKE", groq_api_key="gsk_FAKE")
    assert provider_names(s) == ["groq"]


def test_order_is_read_and_missing_keys_are_skipped():
    s = make_settings(provider_order="claude,cloudflare,groq", anthropic_api_key="sk-ant-FAKE", groq_api_key="gsk_FAKE")
    assert provider_names(s) == ["claude", "groq"]


def test_claude_gets_its_own_summary_trigger_and_history():
    s = make_settings()
    assert summary_trigger("claude", s) == 50000
    assert summary_trigger("cloudflare", s) == 14000
    assert history_limit("claude", s) == 80000


def test_empty_key_counts_as_missing():
    s = make_settings(provider_order="claude,groq", anthropic_api_key="", groq_api_key="gsk_FAKE")
    assert provider_names(s) == ["groq"]


def test_unknown_provider_is_an_error():
    s = make_settings(provider_order="groq,openai", groq_api_key="gsk_FAKE")
    with pytest.raises(ValueError, match="openai"):
        provider_names(s)


def test_no_usable_provider_is_an_error():
    s = make_settings(provider_order="claude")
    with pytest.raises(ValueError):
        provider_names(s)


def test_claude_is_built_without_temperature():
    s = make_settings(anthropic_api_key="sk-ant-FAKE")
    claude = build("claude", s)
    assert claude.model == "claude-haiku-5-5"
    assert claude.temperature is None


def test_cloudflare_sends_empty_text_instead_of_null_for_tool_calls():
    from langchain_core.messages import AIMessage, HumanMessage, ToolMessage

    s = make_settings(cloudflare_account_id="acc123", cloudflare_api_token="cf-FAKE")
    cloudflare = build("cloudflare", s)
    call = {"name": "web_search", "args": {"query": "HPO"}, "id": "call_1"}
    history = [HumanMessage("Ara"), AIMessage("", tool_calls=[call]), ToolMessage("sonuç", tool_call_id="call_1")]

    payload = cloudflare._get_request_payload(history)

    assert payload["messages"][1]["content"] == ""
    assert "acc123" in str(cloudflare.openai_api_base)


def test_claude_request_uses_effort_and_prompt_caching():
    from langchain_core.messages import HumanMessage, SystemMessage

    s = make_settings(anthropic_api_key="sk-ant-FAKE", anthropic_effort="low")
    payload = build("claude", s)._get_request_payload([SystemMessage("sys"), HumanMessage("hi")])

    assert payload["output_config"] == {"effort": "low"}
    assert payload["cache_control"] == {"type": "ephemeral"}
    assert "temperature" not in payload or payload["temperature"] is None


def test_claude_style_chunks_stream_only_the_text():
    from langchain_core.messages import AIMessageChunk

    from app.main import is_thinking

    thinking = AIMessageChunk(content=[{"type": "thinking", "thinking": "", "index": 0}])
    text = AIMessageChunk(content=[{"type": "text", "text": "Merhaba", "index": 1}])

    assert thinking.text == "" and is_thinking(thinking)
    assert text.text == "Merhaba" and not is_thinking(text)
