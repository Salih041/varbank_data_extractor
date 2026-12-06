# Hastalık düzeyindeki HPO paketini üretir: hp.obo + phenotype.hpoa + genes_to_disease.txt (+ HGNC).
# Şartnamedeki hpo_veri_uret_hastalik.py betiğinden uyarlandı. Farkı: hastalıkların genişletilmiş
# kümeleri ve terimlerin ataları dosyaya yazılmaz, yalnızca doğrudan terimler yazılır; eklenti bunları
# açılışta kendisi genişletir (dosya küçük kalır, hesap aynıdır).
#
# Elle çalıştırmak için (dosyalar aynı klasörde olmalı):
#   uv run python -m app.hpo.disease_build <klasör> [çıktı.json.gz]

import csv
import math
import sys
from pathlib import Path

from app.hpo import build

PHENOTYPE_FILE = "phenotype.hpoa"
GENE_DISEASE_FILE = "genes_to_disease.txt"

# Hangi gen-hastalık ilişki türleri kullanılsın? None = hepsi (şartnamedeki betikte olduğu gibi).
ACCEPTED_ASSOCIATIONS = None


def read_tsv_with_meta(path):
    """'#' ile başlayan üst bilgi satırlarını sözlüğe toplar, kalan satırları sütun adlarıyla okur."""
    meta = {}
    lines = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            if line.startswith("#"):
                key, _, value = line[1:].partition(":")
                meta[key.strip()] = value.strip()
            elif line.strip():
                lines.append(line)
    return meta, list(csv.DictReader(lines, delimiter="\t"))


def read_disease_terms(rows, terms, alt_ids):
    """
    Döndürür: (belirtiler, kalıtım, adlar, atlanan NOT sayısı, tanınmayan terimler)
    belirtiler: {hastalık: doğrudan belirti kümesi (aspect P)}, kalıtım: {hastalık: kalıtım terimleri (aspect I)}
    """
    phenotypes = {}
    inheritance = {}
    names = {}
    not_count = 0
    unknown = set()

    for row in rows:
        disease = row["database_id"].strip()
        term = row["hpo_id"].strip()
        if not disease or not term:
            continue
        names.setdefault(disease, row["disease_name"].strip())

        # "NOT": hastalıkta bu belirti yok demek; eşleşmeye katılırsa yanlış sonuç verir.
        if row["qualifier"].strip().upper() == "NOT":
            not_count += 1
            continue

        term = alt_ids.get(term, term)
        if term not in terms:
            unknown.add(term)
            continue

        aspect = row["aspect"].strip().upper()
        if aspect == "P":
            phenotypes.setdefault(disease, set()).add(term)
        elif aspect == "I":
            inheritance.setdefault(disease, set()).add(term)
        # C (klinik seyir) ve M (değiştirici) kullanılmıyor

    return phenotypes, inheritance, names, not_count, unknown


def read_gene_diseases(rows, phenotypes, accepted=ACCEPTED_ASSOCIATIONS):
    """Döndürür: ({ncbi numarası: {"symbol", "diseases"}}, ilişki türü sayıları, belirti kaydı olmayan hastalıklar)"""
    genes = {}
    association_counts = {}
    without_record = set()

    for row in rows:
        symbol = row["gene_symbol"].strip()
        disease = row["disease_id"].strip()
        association = row["association_type"].strip()
        association_counts[association] = association_counts.get(association, 0) + 1

        if not symbol or not disease:
            continue
        if accepted is not None and association not in accepted:
            continue
        if disease not in phenotypes:
            without_record.add(disease)  # eşleştirilecek belirti yok
            continue

        gene_id = row["ncbi_gene_id"].strip().removeprefix("NCBIGene:")
        if gene_id not in genes:
            genes[gene_id] = {"symbol": symbol, "diseases": set()}
        genes[gene_id]["diseases"].add(disease)

    return genes, association_counts, without_record


def compute_disease_ic(phenotypes, ancestors):
    """IC = -log2(terimi taşıyan hastalık sayısı / belirti kaydı olan bütün hastalıklar).
    Hastalığın terimlerine üst terimler de dahildir."""
    count = {}
    for direct in phenotypes.values():
        expanded = set()
        for term in direct:
            expanded |= ancestors[term]
        for term in expanded:
            count[term] = count.get(term, 0) + 1

    total = len(phenotypes)
    # max(0.0, ...) kayan nokta hatasıyla -0.0 çıkmasını önler
    return {term: round(max(0.0, -math.log2(n / total)), 4) for term, n in count.items()}


def build_disease_package(folder, report=None):
    """report verilirse (ör. print), okunan dosyalar hakkında bilgi satırları yazılır."""
    folder = Path(folder)
    say = report or (lambda *args: None)

    version, terms, alt_ids = build.read_obo(folder / build.OBO_FILE)
    ancestors = build.compute_ancestors(terms)

    meta, hpoa_rows = read_tsv_with_meta(folder / PHENOTYPE_FILE)
    phenotypes, inheritance, names, not_count, unknown = read_disease_terms(hpoa_rows, terms, alt_ids)
    say(f"phenotype.hpoa {meta.get('version')}: belirti kaydı olan hastalık {len(phenotypes)}, "
        f"atlanan NOT satırı {not_count}, hp.obo'da olmayan terim {len(unknown)}")

    _, gene_rows = read_tsv_with_meta(folder / GENE_DISEASE_FILE)
    gene_diseases, association_counts, without_record = read_gene_diseases(gene_rows, phenotypes)
    say(f"genes_to_disease: ilişki türleri {association_counts}, hastalığı olan gen {len(gene_diseases)}, "
        f"belirti kaydı olmayan hastalık {len(without_record)}")

    ic = compute_disease_ic(phenotypes, ancestors)

    # HGNC'deki her gen pakete girer. Bağlı hastalığı yoksa liste boş kalır ("HPO kaydı yok").
    genes = {}
    for hgnc in build.read_hgnc(folder / build.HGNC_FILE):
        gene_id = hgnc["ncbi"] or hgnc["hgnc_id"]
        linked = gene_diseases.get(hgnc["ncbi"]) if hgnc["ncbi"] else None
        diseases = sorted(linked["diseases"]) if linked else []
        genes[gene_id] = [hgnc["symbol"], hgnc["ensembl"], hgnc["previous"], diseases]

    # HPO'da olup HGNC'de bulunamayan genler de kaybolmasın.
    for gene_id, linked in gene_diseases.items():
        if gene_id not in genes:
            genes[gene_id] = [linked["symbol"], "", [], sorted(linked["diseases"])]

    # Pakete yalnızca en az bir gene bağlı hastalıklar girer.
    used = set()
    for linked in gene_diseases.values():
        used |= linked["diseases"]
    diseases = {
        d: [names.get(d, ""), sorted(phenotypes[d]), sorted(inheritance.get(d, ()))]
        for d in sorted(used)
    }

    return {
        "version": version,
        "hpoaVersion": meta.get("version", ""),
        "level": "disease",
        "phenotypeRoot": build.PHENOTYPE_ROOT,
        "terms": {t: [v["name"], v["parents"], v["synonyms"]] for t, v in terms.items()},
        "altIds": alt_ids,
        "genes": genes,
        "diseases": diseases,
        "ic": ic,
    }


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit("Kullanım: uv run python -m app.hpo.disease_build <klasör> [çıktı.json.gz]")
    out_path = Path(sys.argv[2] if len(sys.argv) > 2 else "hpo-disease-package.json.gz")
    package = build_disease_package(sys.argv[1], report=print)
    data = build.package_to_gzip(package)
    out_path.write_bytes(data)
    with_diseases = sum(1 for g in package["genes"].values() if g[3])
    print(f"HPO {package['version']}: {len(package['diseases'])} hastalık, {len(package['genes'])} gen "
          f"({with_diseases} hastalığa bağlı), {len(data) / 1e6:.1f} MB gzip -> {out_path}")
