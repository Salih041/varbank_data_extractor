# HPO paket üreticisi. Küçük, uydurma kaynak dosyalar tests/fixtures/hpo/ içinde.
# Ağaç, şartnamedeki kabul testi ağacının gerçek HPO kodlarıyla kurulmuş hali:
#   All > Phenotypic abnormality > Nervous system > Seizure > {Focal, Generalized}
#   Phenotypic abnormality > {Cardiovascular, Skin};  All > Mode of inheritance > AD inheritance

import gzip
import io
import json
import math
from pathlib import Path

import pytest

from app.hpo import build, download

FIXTURES = Path(__file__).parent / "fixtures" / "hpo"

ALL = "HP:0000001"
PA = "HP:0000118"
NS = "HP:0000707"
SZ = "HP:0001250"
FOC = "HP:0007359"
GEN = "HP:0002197"
CARD = "HP:0001626"
SKIN = "HP:0000951"
AD = "HP:0000006"


@pytest.fixture(scope="module")
def obo():
    return build.read_obo(FIXTURES / "hp.obo")


@pytest.fixture(scope="module")
def package():
    return build.build_package(FIXTURES)


def test_obo_version_and_terms(obo):
    version, terms, alt_ids = obo
    assert version == "2026-09-01"
    assert terms[SZ]["name"] == "Seizure"
    assert terms[FOC]["parents"] == [SZ]
    assert "HP:0009999" not in terms  # eskimiş terim
    assert "part_of" not in terms  # [Typedef] bloğu


def test_obo_synonyms_skip_obsolete_ones(obo):
    _, terms, _ = obo
    assert terms[SZ]["synonyms"] == ["Epileptic seizure", "Seizures"]


def test_alt_id_and_replaced_by_translate_to_current_term(obo):
    _, _, alt_ids = obo
    assert alt_ids["HP:0002000"] == FOC  # alt_id
    assert alt_ids["HP:0009999"] == FOC  # replaced_by
    assert "HP:0009998" not in alt_ids  # yerine geçen terimi yok -> eklentide "tanınmayan"


def test_ancestors(obo):
    _, terms, _ = obo
    ancestors = build.compute_ancestors(terms)
    assert ancestors[FOC] == {FOC, SZ, NS, PA, ALL}
    assert ancestors[AD] == {AD, "HP:0000005", ALL}


def test_ic_matches_spec_acceptance_values(package):
    ic = package["ic"]
    assert ic[FOC] == pytest.approx(math.log2(6), abs=1e-4)  # 6 genin 1'inde
    assert ic[SZ] == pytest.approx(1, abs=1e-4)  # 3'ünde
    assert ic[NS] == pytest.approx(0.585, abs=1e-3)  # 4'ünde
    assert ic[PA] == 0 and ic[ALL] == 0  # hepsinde


def test_gene_terms_use_current_codes_and_skip_unknown(package):
    genes = package["genes"]
    assert genes["1"][3] == [FOC]  # eskimiş kod (HP:0009999) FOC'a çevrildi, tekrar etmedi
    assert genes["4"][3] == [NS]  # bilinmeyen HP:1234567 atlandı


def test_every_hgnc_gene_is_in_package(package):
    genes = package["genes"]
    assert genes["1"] == ["A", "ENSG00000000001", ["OLDA"], [FOC]]
    assert genes["2"][2] == ["OLDB1", "OLDB2"]
    assert genes["7"] == ["H", "ENSG00000000007", [], []]  # HGNC'de var, HPO kaydı yok
    assert genes["HGNC:99"] == ["NOENTREZ", "", [], []]  # NCBI numarası yok


def test_hpo_gene_missing_from_hgnc_is_kept(package):
    assert package["genes"]["6"] == ["G", "", [], [AD, CARD]]


def test_package_shape(package):
    assert package["version"] == "2026-09-01"
    assert package["phenotypeRoot"] == PA
    assert package["terms"][FOC] == ["Focal-onset seizure", [SZ], []]
    assert package["altIds"]["HP:0002000"] == FOC


def test_gzip_round_trip(package):
    data = build.package_to_gzip(package)
    assert json.loads(gzip.decompress(data)) == package


class FakeResponse(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()


def test_latest_version_strips_v(monkeypatch):
    monkeypatch.setattr(download.urllib.request, "urlopen",
                        lambda request, timeout: FakeResponse(b'{"tag_name": "v2026-09-01"}'))
    assert download.latest_version() == "2026-09-01"


def test_download_stops_at_size_limit(monkeypatch, tmp_path):
    monkeypatch.setattr(download, "MAX_FILE_BYTES", 10)
    monkeypatch.setattr(download, "CHUNK_BYTES", 4)
    monkeypatch.setattr(download.urllib.request, "urlopen",
                        lambda request, timeout: FakeResponse(b"x" * 20))
    target = tmp_path / "big.txt"
    with pytest.raises(ValueError):
        download.download_file("https://example.org/big.txt", target)
    assert not target.exists()  # yarım dosya kalmadı


def test_download_writes_file(monkeypatch, tmp_path):
    monkeypatch.setattr(download.urllib.request, "urlopen",
                        lambda request, timeout: FakeResponse(b"hello"))
    target = tmp_path / "small.txt"
    assert download.download_file("https://example.org/small.txt", target) == 5
    assert target.read_bytes() == b"hello"
