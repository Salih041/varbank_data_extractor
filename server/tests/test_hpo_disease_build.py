# Hastalık düzeyi HPO paket üreticisi. Uydurma kaynak dosyalar tests/fixtures/hpo/ içinde:
#   phenotype.hpoa: 8 hastalık (7'sinin belirti kaydı var), NOT / I / C satırları, eski ve bilinmeyen kod
#   genes_to_disease.txt: A -> OMIM:1 + OMIM:5, B -> OMIM:2, C -> ORPHA:3, D -> OMIM:4, G -> OMIM:6,
#                         H -> OMIM:7 (belirti kaydı yok), Z -> OMIM:6 (HGNC'de yok)

import math
from pathlib import Path

import pytest

from app.hpo import build, disease_build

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
def package():
    return disease_build.build_disease_package(FIXTURES)


def test_versions_and_level(package):
    assert package["version"] == "2026-09-01"
    assert package["hpoaVersion"] == "2026-09-02"
    assert package["level"] == "disease"
    assert package["phenotypeRoot"] == PA


def test_meta_lines_are_read():
    meta, rows = disease_build.read_tsv_with_meta(FIXTURES / "phenotype.hpoa")
    assert meta["version"] == "2026-09-02"
    assert rows[0]["database_id"] == "OMIM:1"


def test_not_rows_are_skipped_and_aspects_split(package):
    name, phenotypes, inheritance = package["diseases"]["OMIM:1"]
    assert name == "Disease one"
    # Eski kod (HP:0009999) güncel koda çevrildi; NOT işaretli deri terimi girmedi.
    assert phenotypes == [FOC]
    assert inheritance == [AD]


def test_clinical_course_and_unknown_terms_are_ignored(package):
    assert package["diseases"]["OMIM:6"][1] == [CARD]  # C satırı (Seizure) alınmadı
    assert package["diseases"]["OMIM:4"][1] == [NS]  # bilinmeyen HP:1234567 atlandı


def test_disease_without_phenotypes_is_not_linked(package):
    assert "OMIM:7" not in package["diseases"]
    assert package["genes"]["7"] == ["H", "ENSG00000000007", [], []]


def test_only_linked_diseases_are_in_package(package):
    assert "OMIM:8" not in package["diseases"]  # hiçbir gene bağlı değil
    assert sorted(package["diseases"]) == ["OMIM:1", "OMIM:2", "OMIM:4", "OMIM:5", "OMIM:6", "ORPHA:3"]


def test_all_association_types_are_accepted(package):
    assert package["genes"]["3"][3] == ["ORPHA:3"]  # UNKNOWN
    assert package["genes"]["4"][3] == ["OMIM:4"]  # POLYGENIC


def test_genes_link_to_several_diseases(package):
    assert package["genes"]["1"] == ["A", "ENSG00000000001", ["OLDA"], ["OMIM:1", "OMIM:5"]]


def test_gene_missing_from_hgnc_is_kept(package):
    assert package["genes"]["99"] == ["Z", "", [], ["OMIM:6"]]


def test_accepted_associations_can_be_limited():
    _, rows = disease_build.read_tsv_with_meta(FIXTURES / "genes_to_disease.txt")
    phenotypes = {"OMIM:1": {FOC}, "ORPHA:3": {GEN}}
    genes, counts, _ = disease_build.read_gene_diseases(rows, phenotypes, accepted={"MENDELIAN"})
    assert counts == {"MENDELIAN": 6, "UNKNOWN": 1, "POLYGENIC": 1}
    assert list(genes) == ["1"]


def test_ic_is_counted_over_all_diseases_with_phenotypes(package):
    ic = package["ic"]
    total = 7  # belirti kaydı olan hastalıklar: 1, 2, ORPHA:3, 4, 5, 6, 8 (gene bağlı olmasa da)
    assert ic[ALL] == 0
    assert ic[PA] == 0
    assert ic[NS] == round(math.log2(total / 4), 4)
    assert ic[SZ] == round(math.log2(total / 3), 4)
    assert ic[FOC] == round(math.log2(total), 4)
    assert ic[CARD] == round(math.log2(total / 2), 4)
    assert AD not in ic  # kalıtım terimleri IC'ye girmez


def test_package_can_be_gzipped(package):
    assert len(build.package_to_gzip(package)) > 100
