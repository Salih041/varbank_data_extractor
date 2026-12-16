import uuid

from app.agent import tools as tools_module
from app.config import settings
from app.memory import store
from app.memory.rules import FROM_MEMORY
from conftest import config_for, new_thread, read_events, search_call, use_fake_llm, use_fake_tavily

CLINVAR = "ClinVar lookup for ATP1A3 p.Asp801Asn (checked 2026-12-06):\nClassification: Pathogenic"
URL = "https://www.ncbi.nlm.nih.gov/clinvar/variation/36812/"


def config(thread_id):
    return {"configurable": {"thread_id": thread_id}}


def fake_clinvar(monkeypatch):
    calls = []
    monkeypatch.setattr(tools_module.clinvar, "lookup", lambda **args: calls.append(args) or ("NCBI cevabı", []))
    return calls


def test_same_clinvar_variant_comes_from_memory(monkeypatch):
    calls = fake_clinvar(monkeypatch)
    thread = str(uuid.uuid4())
    store.add(thread, "clinvar", CLINVAR, ["ATP1A3", "ATP1A3:P.ASP801ASN"], URL)
    message = tools_module.clinvar_lookup.invoke(
        {"type": "tool_call", "id": "c1", "name": "clinvar_lookup", "args": {"gene": "atp1a3", "protein_change": "p.Asp801Asn"}},
        config(thread),
    )
    assert message.content.startswith(FROM_MEMORY) and "Pathogenic" in message.content
    assert message.artifact == [{"title": "ClinVar (looked up earlier in this conversation)", "url": URL}]
    assert calls == []  # NCBI'a gidilmedi


def test_other_variant_of_the_same_gene_goes_to_clinvar(monkeypatch):
    calls = fake_clinvar(monkeypatch)
    thread = str(uuid.uuid4())
    store.add(thread, "clinvar", CLINVAR, ["ATP1A3", "ATP1A3:P.ASP801ASN"], URL)
    tools_module.clinvar_lookup.invoke({"gene": "ATP1A3", "protein_change": "p.Glu815Lys"}, config(thread))
    assert len(calls) == 1


def test_without_a_chat_or_with_memory_off_the_tool_works_normally(monkeypatch):
    calls = fake_clinvar(monkeypatch)
    thread = str(uuid.uuid4())
    store.add(thread, "clinvar", CLINVAR, ["ATP1A3:P.ASP801ASN"], URL)
    tools_module.clinvar_lookup.invoke({"gene": "ATP1A3", "protein_change": "p.Asp801Asn"})
    monkeypatch.setattr(settings, "memory_enabled", False)
    tools_module.clinvar_lookup.invoke({"gene": "ATP1A3", "protein_change": "p.Asp801Asn"}, config(thread))
    assert len(calls) == 2


def test_same_web_search_in_a_later_question_is_not_sent_again(monkeypatch, client):
    tavily = use_fake_tavily(monkeypatch, [{"title": "AHC", "url": "https://example.org/ahc", "content": "Starts before 18 months."}])
    use_fake_llm(monkeypatch, search_call("AHC onset"), "Cevap 1", search_call("ahc   ONSET"), "Cevap 2")
    thread = new_thread()
    read_events(client.post("/chat", json={"thread_id": thread, "message": "AHC ne zaman başlar?"}))
    events = read_events(client.post("/chat", json={"thread_id": thread, "message": "Tekrar arar mısın?"}))
    assert tavily.queries == ["AHC onset"]  # ikinci arama Tavily'ye gitmedi
    [result] = [data for name, data in events if name == "tool_result"]
    assert result["sources"] == [{"title": "AHC", "url": "https://example.org/ahc"}]
    # Hafızadan dönen sonuç tekrar yazılmadı.
    assert len(store.records(config_for(thread)["configurable"]["thread_id"])) == 1


def test_memory_search_finds_close_records_of_this_chat_only(monkeypatch):
    from app.memory import lookup
    from conftest import fake_embed

    thread, other = str(uuid.uuid4()), str(uuid.uuid4())
    text = "Web result for 'ahc':\nTitle: AHC\nURL: https://example.org/ahc\nStarts before 18 months."
    store.add(thread, "web", text, ["QUERY:ahc"], "https://example.org/ahc", fake_embed(["kayıt"])[0])
    store.add(other, "web", "another chat", [], "", fake_embed(["kayıt"])[0])
    # Sorgu vektörü kaydınkiyle aynı yapılır: arama onu bulmalı, öteki sohbetinkini bulmamalı.
    monkeypatch.setattr(lookup, "embed_query", lambda query: fake_embed(["kayıt"])[0])
    content, sources = lookup.search_memory(config(thread), "age of onset")
    assert "Starts before 18 months" in content and "another chat" not in content
    assert "<<<WEB_RESULTS" in content
    assert sources == [{"title": "Conversation memory (web)", "url": "https://example.org/ahc"}]

    monkeypatch.setattr(lookup, "embed_query", lambda query: fake_embed(["başka bir şey"])[0])
    content, sources = lookup.search_memory(config(thread), "unrelated")
    assert content.startswith("Nothing about this") and sources == []


def test_memory_search_results_are_not_saved_again(monkeypatch, client):
    from langchain_core.messages import AIMessage

    call = AIMessage("", tool_calls=[{"name": "memory_search", "args": {"query": "ahc"}, "id": "m1"}])
    use_fake_llm(monkeypatch, call, "Cevap")
    thread = new_thread()
    events = read_events(client.post("/chat", json={"thread_id": thread, "message": "Ne bulmuştuk?"}))
    assert ("tool_start", {"tool": "memory_search", "query": "Conversation memory: ahc"}) in events
    assert store.records(config_for(thread)["configurable"]["thread_id"]) == []
