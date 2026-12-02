import httpx
import pytest

from app.agent import clinvar
from app.agent.tools import clinvar_lookup
from app.main import clinvar_label


def record(uid, title, protein, classification="Pathogenic"):
    return {
        "uid": uid,
        "title": title,
        "protein_change": protein,
        "germline_classification": {
            "description": classification,
            "review_status": "criteria provided, multiple submitters, no conflicts",
            "last_evaluated": "2026/05/25 00:00",
            "trait_set": [{"trait_name": "Disease X"}, {"trait_name": "Disease X"}, {"trait_name": "not provided"}],
        },
    }


class FakeNcbi:
    # NCBI yerine geçer: hangi sorgunun hangi kimlikleri döndüreceği önceden verilir.
    def __init__(self, searches, records):
        self.searches, self.records, self.calls = searches, records, []

    def __call__(self, path, params):
        self.calls.append((path, params))
        if path == "esearch.fcgi":
            return {"esearchresult": {"idlist": self.searches.get(params["term"], [])}}
        ids = params["id"].split(",")
        return {"result": {"uids": ids, **{i: self.records[i] for i in ids}}}


@pytest.fixture(autouse=True)
def empty_cache():
    clinvar.cache.clear()


def use_ncbi(monkeypatch, searches, records):
    fake = FakeNcbi(searches, records)
    monkeypatch.setattr(clinvar, "ncbi", fake)
    return fake


def test_short_protein_names():
    assert clinvar.short_protein("p.Val333Asp") == "V333D"
    assert clinvar.short_protein("p.Arg222*") == "R222*"
    assert clinvar.short_protein("p.(Arg222Ter)") == "R222*"
    assert clinvar.short_protein("c.998T>A") is None


def test_exact_match_by_gene_and_protein(monkeypatch):
    use_ncbi(monkeypatch, {'ATP1A3[gene] AND "p.Asp801Asn"': ["37107", "999"]},
             {"37107": record("37107", "NM_152296.5(ATP1A3):c.2401G>A (p.Asp801Asn)", "D801N"),
              "999": record("999", "NM_152296.5(ATP1A3):c.2403T>A (p.Asp801Glu)", "D801E", "Uncertain significance")})

    text, sources = clinvar.lookup(gene="ATP1A3", protein_change="p.Asp801Asn")

    exact_part, other_part = text.split("Other ClinVar records")
    assert "Classification: Pathogenic" in exact_part and "D801E" not in exact_part
    assert "Uncertain significance" in other_part and "do not apply" in other_part
    assert "Disease X" in text and text.count("Disease X") == 2  # her kayıtta bir kez, tekrar yok
    assert sources[0]["url"] == "https://www.ncbi.nlm.nih.gov/clinvar/variation/37107/"


def test_variant_missing_from_clinvar(monkeypatch):
    use_ncbi(monkeypatch, {"19[chr] AND 41984947[chrpos38]": ["4277722"]},
             {"4277722": record("4277722", "NM_152296.5(ATP1A3):c.964G>A (p.Val322Ile)", "V322I, V333I, V335I",
                                "Conflicting classifications of pathogenicity")})

    text, _ = clinvar.lookup(gene="ATP1A3", protein_change="p.Val333Asp", chromosome="19", position="41984947")

    assert text.startswith("No ClinVar record was found for this exact variant")
    assert "Conflicting" in text.split("Other ClinVar records")[1]  # başka varyant, ayrı bölümde


def test_lookup_by_clinvar_id(monkeypatch):
    use_ncbi(monkeypatch, {}, {"37107": record("37107", "ATP1A3 p.Asp801Asn", "D801N")})
    text, _ = clinvar.lookup(clinvar_id="37107")
    assert text.startswith("ClinVar records for this exact variant") and "Pathogenic" in text


def test_invalid_input_never_reaches_ncbi(monkeypatch):
    fake = use_ncbi(monkeypatch, {}, {})
    assert "Invalid gene" in clinvar.lookup(gene="ATP1A3 AHC-1P sample", protein_change="p.Asp801Asn")[0]
    assert "Give a ClinVar ID" in clinvar.lookup(gene="ATP1A3")[0]
    assert fake.calls == []


def test_ncbi_error_is_reported_without_crashing(monkeypatch):
    def broken(path, params):
        raise httpx.ConnectError("down")

    monkeypatch.setattr(clinvar, "ncbi", broken)
    text, sources = clinvar.lookup(gene="ATP1A3", protein_change="p.Asp801Asn")
    assert "could not be reached" in text and sources == []


def test_same_query_is_cached(monkeypatch):
    fake = use_ncbi(monkeypatch, {'ATP1A3[gene] AND "p.Asp801Asn"': ["37107"]},
                    {"37107": record("37107", "ATP1A3 p.Asp801Asn", "D801N")})
    clinvar.lookup(gene="ATP1A3", protein_change="p.Asp801Asn")
    clinvar.lookup(gene="atp1a3", protein_change="p.Asp801Asn")
    assert len(fake.calls) == 2  # bir esearch + bir esummary; ikinci sorgu önbellekten


def test_tool_returns_text_and_sources(monkeypatch):
    use_ncbi(monkeypatch, {'ATP1A3[gene] AND "p.Asp801Asn"': ["37107"]},
             {"37107": record("37107", "ATP1A3 p.Asp801Asn", "D801N")})
    call = {"name": "clinvar_lookup", "args": {"gene": "ATP1A3", "protein_change": "p.Asp801Asn"}, "id": "c1", "type": "tool_call"}
    message = clinvar_lookup.invoke(call)
    assert "Pathogenic" in message.content and message.artifact[0]["title"].startswith("ClinVar:")


def test_panel_label():
    assert clinvar_label({"gene": "ATP1A3", "protein_change": "p.Val333Asp"}) == "ClinVar: ATP1A3 p.Val333Asp"
    assert clinvar_label({"chromosome": "19", "position": "41984946"}) == "ClinVar: chr19:41984946"


def test_rate_limited_request_is_retried_once(monkeypatch):
    responses = [httpx.Response(429), httpx.Response(200, json={"esearchresult": {"idlist": ["1"]}})]

    def fake_get(url, params, timeout):
        response = responses.pop(0)
        response.request = httpx.Request("GET", url)
        return response

    monkeypatch.setattr(clinvar.httpx, "get", fake_get)
    monkeypatch.setattr(clinvar.time, "sleep", lambda s: None)
    assert clinvar.search("x") == ["1"]


def test_unknown_clinvar_id_means_no_record(monkeypatch):
    use_ncbi(monkeypatch, {}, {"999999999": {"uid": "999999999", "error": "cannot get document summary"}})
    text, sources = clinvar.lookup(clinvar_id="999999999")
    assert text.startswith("No ClinVar record was found") and sources == []
