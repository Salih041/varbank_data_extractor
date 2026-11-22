# HPO paketini üretir: hp.obo + genes_to_phenotype.txt + hgnc_complete_set.txt -> eklentinin kullandığı JSON.
# docs/sartname/hpo_data_uretici.py dosyasından uyarlandı (obo_oku, gen_terimlerini_oku, ic_hesapla).
# Paket biçimi eklentideki src/shared/hpo/match.js dosyasının başında açıklanıyor.
#
# Elle çalıştırmak için (üç dosya aynı klasörde olmalı):
#   uv run python -m app.hpo.build <klasör> [çıktı.json.gz]

import csv
import gzip
import json
import math
import sys
from pathlib import Path

PHENOTYPE_ROOT = "HP:0000118"  # "Phenotypic abnormality": yalnızca bunun altındaki terimler belirtidir

OBO_FILE = "hp.obo"
GENES_FILE = "genes_to_phenotype.txt"
HGNC_FILE = "hgnc_complete_set.txt"


def save_block(block, terms, alt_ids, replaced_by):
    """Okunan bir [Term] bloğunu sözlüklere yazar. Eskimiş terim yalnızca replaced_by için tutulur."""
    if block is None or not block["id"].startswith("HP:"):
        return
    if block["obsolete"]:
        if block["replaced_by"]:
            replaced_by[block["id"]] = block["replaced_by"]
        return
    terms[block["id"]] = {
        "name": block["name"],
        "parents": block["parents"],
        "synonyms": block["synonyms"],
    }
    for old in block["alt_ids"]:
        alt_ids[old] = block["id"]


def read_obo(path):
    """Döndürür: sürüm, terimler {id: {name, parents, synonyms}}, eski kod -> güncel kod sözlüğü."""
    version = ""
    terms = {}
    alt_ids = {}
    replaced_by = {}
    current = None  # okunmakta olan [Term] bloğu

    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line.startswith("data-version:"):
                version = line.split("/")[-1].strip()  # "hp/releases/2026-09-01" -> "2026-09-01"
            elif line.startswith("["):
                save_block(current, terms, alt_ids, replaced_by)
                current = None
                if line == "[Term]":
                    current = {"id": "", "name": "", "parents": [], "synonyms": [], "alt_ids": [],
                               "obsolete": False, "replaced_by": ""}
            elif current is None:
                continue
            elif line.startswith("id: "):
                current["id"] = line[4:]
            elif line.startswith("name: "):
                current["name"] = line[6:]
            elif line.startswith("is_a: "):
                current["parents"].append(line.split()[1])
            elif line.startswith("alt_id: "):
                current["alt_ids"].append(line.split()[1])
            elif line.startswith("synonym: ") and "obsolete_synonym" not in line:
                current["synonyms"].append(line.split('"')[1])
            elif line == "is_obsolete: true":
                current["obsolete"] = True
            elif line.startswith("replaced_by: "):
                current["replaced_by"] = line.split()[1]
        save_block(current, terms, alt_ids, replaced_by)

    # Eskimiş terimin yerine geçen terim de bir alt_id olabilir; sonunda güncel bir terime varmalı.
    for old, new in replaced_by.items():
        new = alt_ids.get(new, new)
        if new in terms and old not in alt_ids:
            alt_ids[old] = new

    # Üst terim listesinde yalnızca geçerli terimler kalsın.
    for term in terms.values():
        term["parents"] = [p for p in term["parents"] if p in terms]

    return version, terms, alt_ids


def compute_ancestors(terms):
    """Her terim için kendisi ve bütün üst terimlerinden oluşan küme."""
    ancestors = {}
    for term_id in terms:
        found = set()
        to_visit = [term_id]
        while to_visit:
            current = to_visit.pop()
            if current in found:
                continue
            found.add(current)
            to_visit.extend(terms[current]["parents"])
        ancestors[term_id] = found
    return ancestors


def read_gene_terms(path, terms, alt_ids):
    """Döndürür: {ncbi_gene_id: {"symbol": ..., "terms": doğrudan terim kümesi}}"""
    genes = {}
    with open(path, encoding="utf-8") as f:
        for row in csv.DictReader(f, delimiter="\t"):
            term = alt_ids.get(row["hpo_id"], row["hpo_id"])  # eski kodu güncel koda çevir
            if term not in terms:
                continue
            gene_id = row["ncbi_gene_id"]
            if gene_id not in genes:
                genes[gene_id] = {"symbol": row["gene_symbol"], "terms": set()}
            genes[gene_id]["terms"].add(term)
    return genes


def read_hgnc(path):
    """HGNC'deki bütün genler: sembol, Ensembl kimliği, eski semboller, NCBI numarası."""
    genes = []
    with open(path, encoding="utf-8") as f:
        for row in csv.DictReader(f, delimiter="\t"):
            previous = row["prev_symbol"].strip('"').split("|")
            genes.append({
                "hgnc_id": row["hgnc_id"],
                "symbol": row["symbol"],
                "ensembl": row["ensembl_gene_id"],
                "previous": [p for p in previous if p],
                "ncbi": row["entrez_id"],
            })
    return genes


def compute_ic(gene_terms, ancestors):
    """IC = -log2(terimi taşıyan gen sayısı / toplam gen sayısı). Genin terimlerine üst terimler de dahil."""
    count = {}
    for gene in gene_terms.values():
        expanded = set()
        for term in gene["terms"]:
            expanded |= ancestors[term]
        for term in expanded:
            count[term] = count.get(term, 0) + 1

    total = len(gene_terms)
    return {term: round(-math.log2(n / total), 4) for term, n in count.items()}


def build_package(folder):
    folder = Path(folder)
    version, terms, alt_ids = read_obo(folder / OBO_FILE)
    ancestors = compute_ancestors(terms)
    gene_terms = read_gene_terms(folder / GENES_FILE, terms, alt_ids)
    ic = compute_ic(gene_terms, ancestors)

    # HGNC'deki her gen pakete girer. HPO terimi yoksa liste boş kalır ("HPO kaydı yok").
    genes = {}
    for hgnc in read_hgnc(folder / HGNC_FILE):
        gene_id = hgnc["ncbi"] or hgnc["hgnc_id"]
        hpo = gene_terms.get(hgnc["ncbi"]) if hgnc["ncbi"] else None
        direct = sorted(hpo["terms"]) if hpo else []
        genes[gene_id] = [hgnc["symbol"], hgnc["ensembl"], hgnc["previous"], direct]

    # HPO'da olup HGNC'de NCBI numarasıyla bulunamayan genler de kaybolmasın.
    for gene_id, hpo in gene_terms.items():
        if gene_id not in genes:
            genes[gene_id] = [hpo["symbol"], "", [], sorted(hpo["terms"])]

    return {
        "version": version,
        "phenotypeRoot": PHENOTYPE_ROOT,
        "terms": {t: [v["name"], v["parents"], v["synonyms"]] for t, v in terms.items()},
        "altIds": alt_ids,
        "genes": genes,
        "ic": ic,
    }


def package_to_gzip(package):
    raw = json.dumps(package, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    return gzip.compress(raw)


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit("Kullanım: uv run python -m app.hpo.build <klasör> [çıktı.json.gz]")
    out_path = Path(sys.argv[2] if len(sys.argv) > 2 else "hpo-package.json.gz")
    package = build_package(sys.argv[1])
    data = package_to_gzip(package)
    out_path.write_bytes(data)
    with_terms = sum(1 for g in package["genes"].values() if g[3])
    print(f"HPO {package['version']}: {len(package['terms'])} terim, {len(package['genes'])} gen "
          f"({with_terms} HPO kayıtlı), {len(data) / 1e6:.1f} MB gzip -> {out_path}")
