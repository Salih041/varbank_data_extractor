import uuid

import numpy as np

from app.memory import store


def new_thread():
    return str(uuid.uuid4())


def unit(*values):
    vector = np.array(values, dtype=np.float32)
    return vector / np.linalg.norm(vector)


def test_add_and_read_back_with_vector():
    thread = new_thread()
    assert store.add(thread, "clinvar", "ATP1A3 p.Asp801Asn: Pathogenic", ["ATP1A3", "atp1a3:p.Asp801Asn"], "https://x", unit(1, 0))
    [record] = store.records(thread)
    assert record["kind"] == "clinvar"
    assert record["keys"] == ["ATP1A3", "ATP1A3:P.ASP801ASN"]
    assert record["source"] == "https://x"
    [found] = store.search(thread, unit(1, 0), limit=1, min_score=0.5)
    assert found["score"] > 0.99


def test_same_text_is_not_saved_twice():
    thread = new_thread()
    assert store.add(thread, "web", "AHC starts before 18 months")
    assert not store.add(thread, "web", "AHC starts before 18 months")
    assert len(store.records(thread)) == 1


def test_records_belong_to_their_own_thread():
    first, second = new_thread(), new_thread()
    store.add(first, "web", "only in the first chat", ["ATP1A3"])
    assert store.records(second) == []
    assert store.by_keys(second, ["ATP1A3"]) == []


def test_by_keys_matches_any_key_ignoring_case_newest_first():
    thread = new_thread()
    store.add(thread, "clinvar", "old ATP1A3 result", ["ATP1A3"])
    store.add(thread, "web", "SCN1A article", ["SCN1A"])
    store.add(thread, "web", "new ATP1A3 article", ["ATP1A3", "HP:0001269"])
    found = store.by_keys(thread, ["atp1a3", "TTN"])
    assert [r["text"] for r in found] == ["new ATP1A3 article", "old ATP1A3 result"]
    assert [r["text"] for r in store.by_keys(thread, ["ATP1A3"], kind="clinvar")] == ["old ATP1A3 result"]
    assert store.by_keys(thread, []) == []


def test_codes_must_match_exactly():
    # HP:0001250 (Seizure) ile HP:0001251 (Ataxia) farklı anahtarlardır.
    thread = new_thread()
    store.add(thread, "web", "about ataxia", ["HP:0001251"])
    assert store.by_keys(thread, ["HP:0001250"]) == []


def test_latest_returns_last_records_of_a_kind():
    thread = new_thread()
    for i in range(4):
        store.add(thread, "ask_user", f"answer {i}")
    store.add(thread, "web", "not an answer")
    assert [r["text"] for r in store.latest(thread, "ask_user", 2)] == ["answer 2", "answer 3"]


def test_search_orders_by_similarity_and_skips_weak_or_missing_vectors():
    thread = new_thread()
    store.add(thread, "web", "close", vector=unit(1, 0.1))
    store.add(thread, "web", "far", vector=unit(0, 1))
    store.add(thread, "ask_user", "no vector")
    found = store.search(thread, unit(1, 0), limit=3, min_score=0.5)
    assert [r["text"] for r in found] == ["close"]
    assert found[0]["score"] > 0.99


def test_delete_thread_removes_only_that_chat():
    first, second = new_thread(), new_thread()
    store.add(first, "web", "first")
    store.add(second, "web", "second")
    store.delete_thread(first)
    assert store.records(first) == []
    assert len(store.records(second)) == 1
