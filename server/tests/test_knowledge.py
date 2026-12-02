# Varbank rehberi (RAG) testleri. Gerçek embedding modeli yerine kelimelerden vektör üreten sahte bir model kullanılır.

import hashlib

import numpy as np
import pytest
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage

from app import knowledge
from app.agent.graph import MAX_DOCS_PER_TURN, tool_limit_reached
from app.agent.tools import varbank_docs_search
from app.knowledge import chunks as chunks_module
from app.knowledge import embed, store
from conftest import new_thread, read_events, use_fake_llm

GUIDE = """# Guide

intro text

## Variant columns: VarFreq
VarFreq is the gnomAD population frequency.
Source: Varbank Help

## Sample genotype fields: caller letters
CI lists caller letters such as H for HaplotypeCaller.
Source: Varbank Help
"""


def word_vector(text):
    # Sahte embedding: her kelime 64 boyutlu vektörde bir yere düşer. Ortak kelime = yakın vektör.
    vector = np.zeros(64, dtype=np.float32)
    for word in text.lower().replace(":", " ").replace(".", " ").split():
        vector[int(hashlib.md5(word.encode()).hexdigest(), 16) % 64] += 1
    return vector


@pytest.fixture
def fake_knowledge(monkeypatch, tmp_path):
    path = tmp_path / "guide.md"
    path.write_text(GUIDE, encoding="utf-8")
    calls = {"documents": 0}

    def embed_documents(texts):
        calls["documents"] += 1
        return embed.normalize([word_vector(t) for t in texts])

    monkeypatch.setattr(chunks_module, "GUIDE_PATH", path)
    monkeypatch.setattr(embed, "embed_documents", embed_documents)
    monkeypatch.setattr(embed, "embed_query", lambda text: embed.normalize([word_vector(text)])[0])
    monkeypatch.setattr(embed, "get_model", lambda: None)
    monkeypatch.setattr(knowledge, "MIN_SCORE", 0.3)
    monkeypatch.setattr(store, "memory", {"chunks": [], "vectors": None, "fingerprint": None})
    monkeypatch.setattr(knowledge, "status", {"ready": False, "error": None})
    return calls


def test_guide_is_split_by_headings():
    chunks = chunks_module.split_chunks(GUIDE)
    assert [c["heading"] for c in chunks] == ["Variant columns: VarFreq", "Sample genotype fields: caller letters"]
    assert chunks[0]["text"].startswith("VarFreq is the gnomAD")


def test_real_guide_chunks_are_small_and_cite_a_source():
    chunks = chunks_module.load_chunks()
    assert len(chunks) >= 40
    for chunk in chunks:
        assert len(chunk["text"]) < 1500, chunk["heading"]
        assert "\nSource: " in chunk["text"] or chunk["text"].startswith("Source: "), chunk["heading"]


def test_fingerprint_changes_with_text_or_model():
    chunks = chunks_module.split_chunks(GUIDE)
    base = chunks_module.fingerprint(chunks, "model-a")
    assert chunks_module.fingerprint(chunks, "model-b") != base
    changed = [dict(chunks[0], text="changed"), chunks[1]]
    assert chunks_module.fingerprint(changed, "model-a") != base


def test_prepare_indexes_once_and_search_finds_the_right_section(fake_knowledge):
    assert knowledge.search("VarFreq") is None  # henüz hazır değil

    knowledge.prepare()
    knowledge.prepare()  # parmak izi aynı: yeniden vektöre çevrilmez

    assert fake_knowledge["documents"] == 1
    results = knowledge.search("caller letters HaplotypeCaller")
    assert results[0]["heading"] == "Sample genotype fields: caller letters"
    assert knowledge.search("bake bread tomorrow") == []


def test_failed_preparation_does_not_crash(monkeypatch, fake_knowledge):
    def broken(texts):
        raise RuntimeError("model download failed")

    monkeypatch.setattr(embed, "embed_documents", broken)
    knowledge.prepare_safely()
    assert knowledge.status == {"ready": False, "error": "RuntimeError"}


def test_tool_returns_sections_and_titles(fake_knowledge):
    knowledge.prepare()
    message = varbank_docs_search.invoke(
        {"type": "tool_call", "id": "1", "name": "varbank_docs_search", "args": {"query": "VarFreq gnomAD"}}
    )
    assert "Section: Variant columns: VarFreq" in message.content
    assert message.artifact[0] == {"title": "Varbank guide: Variant columns: VarFreq"}


def test_tool_says_when_guide_is_unavailable_or_silent(fake_knowledge):
    assert "not available" in varbank_docs_search.invoke({"query": "VarFreq"})
    knowledge.prepare()
    assert "no section" in varbank_docs_search.invoke({"query": "bake bread tomorrow"})


def test_docs_search_limit_forces_an_answer():
    calls = []
    for i in range(MAX_DOCS_PER_TURN):
        calls += [
            AIMessage("", tool_calls=[{"name": "varbank_docs_search", "args": {"query": f"q{i}"}, "id": f"d{i}"}]),
            ToolMessage("result", tool_call_id=f"d{i}", name="varbank_docs_search"),
        ]
    assert not tool_limit_reached([HumanMessage("question")] + calls[:-2])
    assert tool_limit_reached([HumanMessage("question")] + calls)


def test_panel_shows_guide_step_and_sources(monkeypatch, client, fake_knowledge):
    knowledge.prepare()
    call = AIMessage("", tool_calls=[{"name": "varbank_docs_search", "args": {"query": "caller letters"}, "id": "d1"}])
    use_fake_llm(monkeypatch, call, "H stands for HaplotypeCaller.")

    events = read_events(client.post("/chat", json={"thread_id": new_thread(), "message": "What does CI=HMPT mean?"}))

    assert ("tool_start", {"tool": "varbank_docs_search", "query": "Varbank guide: caller letters"}) in events
    result = next(data for name, data in events if name == "tool_result")
    assert result["sources"][0] == {"title": "Varbank guide: Sample genotype fields: caller letters"}
