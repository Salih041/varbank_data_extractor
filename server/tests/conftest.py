# Testler gerçek Groq'a veya Tavily'ye istek atmaz: model ve arama istemcisi sahteleriyle değiştirilir.

import json
import os
import re

# .env olmayan ortamda da app yüklenebilsin
os.environ.setdefault("GROQ_API_KEY", "gsk_FAKEtest12345")
os.environ.setdefault("TAVILY_API_KEY", "tvly-FAKEtest12345")
# Testler .env'deki sağlayıcı sırasından etkilenmesin.
os.environ["PROVIDER_ORDER"] = "groq"
# Testler gerçek konuşma veritabanına yazmaz; her şey bellekte kalır.
os.environ["CHECKPOINT_DB"] = ":memory:"
os.environ["USAGE_DB"] = ":memory:"
os.environ["MEMORY_DB"] = ":memory:"
# Testler sabit bir erişim anahtarı kullanır (gerçek .env anahtarı değil).
os.environ["ACCESS_KEY"] = "test-access-key-123"

import uuid

import numpy as np
import pytest
from fastapi.testclient import TestClient
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage, AIMessageChunk
from langchain_core.outputs import ChatGenerationChunk

from app.agent import graph as graph_module
from app.agent import tools as tools_module
from app import auth, rate_limit
from app.main import app, thread_key
from app.memory import rules as memory_rules


class FakeLLM(GenericFakeChatModel):
    # Hazır sahte model araç çağrılarını akışta veremiyor; bu sürüm metni kelime kelime,
    # araç çağrısını tek parça olarak verir.
    def _stream(self, messages, stop=None, run_manager=None, **kwargs):
        message = self._generate(messages).generations[0].message
        reasoning = message.additional_kwargs.get("reasoning_content")
        if reasoning:  # gpt-oss gibi modellerin "düşünme" parçası: metni boş
            yield ChatGenerationChunk(message=AIMessageChunk(content="", additional_kwargs={"reasoning_content": reasoning}))
        if message.tool_calls:
            chunks = [
                {"name": c["name"], "args": json.dumps(c["args"]), "id": c["id"], "index": i}
                for i, c in enumerate(message.tool_calls)
            ]
            yield ChatGenerationChunk(message=AIMessageChunk(content="", tool_call_chunks=chunks))
            return
        for part in re.split(r"(\s)", message.content):
            if part:
                yield ChatGenerationChunk(message=AIMessageChunk(content=part))


def use_fake_llm(monkeypatch, *replies):
    # replies: metin (normal cevap) veya AIMessage (ör. araç çağrısı içeren cevap)
    messages = [r if isinstance(r, AIMessage) else AIMessage(r) for r in replies]
    fake = FakeLLM(messages=iter(messages))
    use_model(monkeypatch, fake)


def use_model(monkeypatch, model, answer_only=None, history_tokens=3000):
    # Gerçek sağlayıcıların yerine tek bir sahte sağlayıcı koyar.
    provider = graph_module.Provider("test", model, answer_only or model, history_tokens)
    monkeypatch.setattr(graph_module, "providers", [provider])
    monkeypatch.setattr(graph_module, "skip_until", {})


def search_call(query):
    return AIMessage("", tool_calls=[{"name": "web_search", "args": {"query": query}, "id": "call_1"}])


def ask_call(question, options=None):
    args = {"question": question, "options": options or []}
    return AIMessage("", tool_calls=[{"name": "ask_user", "args": args, "id": "call_ask"}])


class FakeTavily:
    def __init__(self, results):
        self.results = results
        self.queries = []

    def search(self, query, max_results, timeout):
        self.queries.append(query)
        return {"results": self.results}


def use_fake_tavily(monkeypatch, results):
    fake = FakeTavily(results)
    monkeypatch.setattr(tools_module, "tavily", fake)
    return fake


def new_thread():
    # Her test kendi konuşmasını açar; önceki testlerin mesajları karışmaz.
    return str(uuid.uuid4())


def read_events(response):
    # SSE metnini [(olay_adı, veri), ...] listesine çevirir.
    events = []
    for block in response.text.strip().split("\n\n"):
        name, data = block.split("\n")
        events.append((name.removeprefix("event: "), json.loads(data.removeprefix("data: "))))
    return events


INSTALL_ID = "0b5e8c1d-2f4a-4c3b-9d7e-6a1f2e3d4c5b"
ACCESS_KEY = os.environ["ACCESS_KEY"]


def config_for(thread):
    # Sunucunun bu kurulum + konuşma için kullandığı checkpointer ayarı.
    return {"configurable": {"thread_id": thread_key(INSTALL_ID, thread)}}


@pytest.fixture
def client():
    rate_limit.reset()
    auth.reset()
    headers = {"X-Install-Id": INSTALL_ID, "Authorization": f"Bearer {ACCESS_KEY}"}
    return TestClient(app, headers=headers)


def fake_embed(texts):
    # Gerçek embedding modeli testlerde yüklenmez: metinden türetilen sabit, uzunluğu 1 olan bir vektör.
    vectors = []
    for text in texts:
        rng = np.random.default_rng(sum(text.encode()) % 2**32)
        vector = rng.normal(size=384).astype(np.float32)
        vectors.append(vector / np.linalg.norm(vector))
    return np.array(vectors)


@pytest.fixture(autouse=True)
def no_real_embedding(monkeypatch):
    monkeypatch.setattr(memory_rules, "embed_documents", fake_embed)
