import uuid

from langchain_core.messages import AIMessage, HumanMessage, ToolMessage

from app.agent.prompts import WEB_CLOSE, WEB_OPEN
from app.memory import keys, rules, store
from conftest import config_for, fake_embed, new_thread, read_events, search_call, use_fake_llm, use_fake_tavily

CLINVAR_TEXT = (
    "ClinVar records for this exact variant:\n"
    "- NM_152296.5(ATP1A3):c.2401G>A (p.Asp801Asn)\n"
    "  Classification: Pathogenic\n"
    "  Review status: criteria provided, multiple submitters, no conflicts\n"
    "  https://www.ncbi.nlm.nih.gov/clinvar/variation/36812/"
)
WEB_TEXT = (
    f"{WEB_OPEN}\nTitle: AHC overview\nURL: https://example.org/ahc\nSymptoms begin before 18 months; ATP1A3 is the main gene."
    f"\n\nTitle: Second\nURL: https://example.org/2\nHP:0001269 hemiplegia\n{WEB_CLOSE}"
)


def tool_step(name, content, args, artifact=None, status="success"):
    call = AIMessage("", tool_calls=[{"name": name, "args": args, "id": "c1"}])
    return [HumanMessage("soru"), call, ToolMessage(content, tool_call_id="c1", name=name, artifact=artifact, status=status)]


def test_keys_from_text():
    found = keys.from_text("ATP1A3 p.Asp801Asn, HP:0001250, [MIM:614820], CLINVAR=36812, DNA and TTN")
    assert {"ATP1A3", "ATP1A3:P.ASP801ASN", "HP:0001250", "OMIM:614820", "CLINVAR:36812"} <= set(found)
    # Metinlerde rakamsız büyük harfli sözcükler alınmaz; kullanıcının sorusunda alınır.
    assert "DNA" not in found and "TTN" not in found
    assert "TTN" in keys.from_text("TTN varyantı neydi?", all_symbols=True)


def test_clinvar_rule_keys_the_exact_variant():
    [item] = rules.items_for(*rules.latest_tool_results(tool_step(
        "clinvar_lookup", CLINVAR_TEXT, {"gene": "ATP1A3", "protein_change": "p.Asp801Asn"},
        [{"title": "ClinVar", "url": "https://www.ncbi.nlm.nih.gov/clinvar/variation/36812/"}])
    )[0])
    assert item["kind"] == "clinvar" and item["embed"]
    assert {"ATP1A3", "ATP1A3:P.ASP801ASN", "CLINVAR:36812"} <= {k.upper() for k in item["keys"]}
    assert "Pathogenic" in item["text"] and item["source"].endswith("/36812/")


def test_clinvar_errors_are_not_saved():
    step = tool_step("clinvar_lookup", "ClinVar could not be reached right now. Do not guess.", {"gene": "ATP1A3"})
    assert rules.items_for(*rules.latest_tool_results(step)[0]) == []


def test_web_rule_saves_each_result_with_the_query_key():
    items = rules.items_for(*rules.latest_tool_results(tool_step("web_search", WEB_TEXT, {"query": "AHC  Onset Age"}))[0])
    assert [i["source"] for i in items] == ["https://example.org/ahc", "https://example.org/2"]
    assert all("QUERY:ahc onset age" in i["keys"] for i in items)
    assert "ATP1A3" in items[0]["keys"] and "HP:0001269" in items[1]["keys"]
    assert WEB_OPEN not in items[0]["text"]


def test_ask_user_rule_has_no_vector():
    step = tool_step("ask_user", "The user answered: 5 yaşında bir kız", {"question": "Hastanın yaşı?"})
    [item] = rules.items_for(*rules.latest_tool_results(step)[0])
    assert item["kind"] == "ask_user" and not item["embed"]
    assert item["text"] == "Asked the user: Hastanın yaşı?\nUser answered: 5 yaşında bir kız"


def test_tools_outside_the_list_and_memory_answers_are_not_saved():
    assert rules.items_for(*rules.latest_tool_results(tool_step("varbank_docs_search", "Section: x", {"query": "x"}))[0]) == []
    step = tool_step("web_search", f"{rules.FROM_MEMORY}\n{WEB_TEXT}", {"query": "q"})
    assert rules.items_for(*rules.latest_tool_results(step)[0]) == []
    assert rules.items_for(*rules.latest_tool_results(tool_step("web_search", "boom", {"query": "q"}, status="error"))[0]) == []


def test_remember_writes_vectors_and_skips_duplicates():
    thread = str(uuid.uuid4())
    step = tool_step("web_search", WEB_TEXT, {"query": "ahc"})
    assert rules.remember(thread, step) == 2
    assert rules.remember(thread, step) == 0
    # İki kayıt da vektörle yazıldı: eşik olmadan yapılan arama ikisini de bulur.
    assert len(store.search(thread, fake_embed(["anything"])[0], limit=5, min_score=-1)) == 2


def test_a_real_chat_fills_the_memory(monkeypatch, client):
    use_fake_tavily(monkeypatch, [{"title": "AHC", "url": "https://example.org/ahc", "content": "ATP1A3 causes AHC."}])
    use_fake_llm(monkeypatch, search_call("ATP1A3 AHC"), "ATP1A3 AHC'ye yol açar.")
    thread = new_thread()
    events = read_events(client.post("/chat", json={"thread_id": thread, "message": "ATP1A3 nedir?"}))
    assert events[-1][0] == "done"
    [record] = store.records(config_for(thread)["configurable"]["thread_id"])
    assert record["kind"] == "web" and "ATP1A3" in record["keys"]


def test_memory_can_be_turned_off(monkeypatch, client):
    from app.config import settings

    monkeypatch.setattr(settings, "memory_enabled", False)
    use_fake_tavily(monkeypatch, [{"title": "AHC", "url": "https://example.org/ahc", "content": "ATP1A3 causes AHC."}])
    use_fake_llm(monkeypatch, search_call("ATP1A3 AHC"), "Cevap")
    thread = new_thread()
    read_events(client.post("/chat", json={"thread_id": thread, "message": "ATP1A3 nedir?"}))
    assert store.records(config_for(thread)["configurable"]["thread_id"]) == []
