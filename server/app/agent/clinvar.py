# ClinVar'dan bir varyantın güncel klinik sınıflamasını bulur (NCBI E-utilities).
# Sorguya yalnızca gen adı, protein değişikliği, GRCh38 konumu ya da ClinVar numarası girer.

import re
import time

import httpx

from app.config import settings

EUTILS = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils"
TIMEOUT_SECONDS = 15
MAX_IDS = 10
MAX_RESULTS = 3
CACHE_SECONDS = 24 * 60 * 60

# Aynı sorgu 24 saat boyunca NCBI'a tekrar gönderilmez: {anahtar: (zaman, sonuç)}
cache: dict[tuple, tuple[float, tuple[str, list]]] = {}

AMINO_ACIDS = {
    "Ala": "A", "Arg": "R", "Asn": "N", "Asp": "D", "Cys": "C", "Gln": "Q", "Glu": "E", "Gly": "G", "His": "H",
    "Ile": "I", "Leu": "L", "Lys": "K", "Met": "M", "Phe": "F", "Pro": "P", "Ser": "S", "Thr": "T", "Trp": "W",
    "Tyr": "Y", "Val": "V", "Ter": "*",
}

# Girdi kontrolleri: tablo satırı, numune adı ya da başka metin sorguya giremesin.
GENE_RE = re.compile(r"^[A-Za-z0-9-]{1,20}$")
PROTEIN_RE = re.compile(r"^p\.\(?([A-Z][a-z]{2})(\d{1,5})([A-Z][a-z]{2}|\*|=)\)?$")
CHROMOSOME_RE = re.compile(r"^(?:chr)?([0-9]{1,2}|X|Y|MT)$", re.IGNORECASE)


def short_protein(protein_change: str) -> str | None:
    # "p.Val333Asp" -> "V333D", "p.Arg222Ter" / "p.Arg222*" -> "R222*" (ClinVar'ın kısa yazımı)
    match = PROTEIN_RE.match(protein_change.strip())
    if not match:
        return None
    ref, pos, alt = match.groups()
    if ref not in AMINO_ACIDS:
        return None
    alt_short = alt if alt in ("*", "=") else AMINO_ACIDS.get(alt)
    if alt_short is None:
        return None
    return f"{AMINO_ACIDS[ref]}{pos}{alt_short}"


def ncbi(path: str, params: dict) -> dict:
    params = {**params, "db": "clinvar", "retmode": "json", "tool": "table-extractor"}
    if settings.ncbi_api_key is not None:
        params["api_key"] = settings.ncbi_api_key.get_secret_value()
    # NCBI anahtarsız saniyede 3 isteğe izin veriyor; aşılınca (429) kısa bir bekleyip bir kez daha denenir.
    for attempt in range(2):
        response = httpx.get(f"{EUTILS}/{path}", params=params, timeout=TIMEOUT_SECONDS)
        if response.status_code != 429 or attempt == 1:
            break
        time.sleep(1.1)
    response.raise_for_status()
    return response.json()


def search(term: str) -> list[str]:
    return ncbi("esearch.fcgi", {"term": term, "retmax": MAX_IDS})["esearchresult"]["idlist"]


def summaries(ids: list[str]) -> list[dict]:
    if not ids:
        return []
    result = ncbi("esummary.fcgi", {"id": ",".join(ids)})["result"]
    # Olmayan bir numara için NCBI içi boş (başlıksız ya da "error" alanlı) bir kayıt döndürür.
    records = [result[uid] for uid in result.get("uids", []) if uid in result]
    return [r for r in records if r.get("title") and "error" not in r]


def describe(record: dict) -> str:
    germline = record.get("germline_classification") or {}
    conditions = [t.get("trait_name") for t in germline.get("trait_set", []) if t.get("trait_name")]
    conditions = list(dict.fromkeys(c for c in conditions if c not in ("not provided", "not specified")))[:3]
    last = (germline.get("last_evaluated") or "").split(" ")[0]
    return (
        f"- {record.get('title')}\n"
        f"  Classification: {germline.get('description') or 'not given'}\n"
        f"  Review status: {germline.get('review_status') or 'not given'}\n"
        f"  Last evaluated: {last or 'not given'}\n"
        f"  Conditions: {', '.join(conditions) or 'not given'}\n"
        f"  {url(record)}"
    )


def url(record: dict) -> str:
    return f"https://www.ncbi.nlm.nih.gov/clinvar/variation/{record['uid']}/"


def lookup(gene: str = "", protein_change: str = "", chromosome: str = "", position: str = "", clinvar_id: str = ""):
    """(modele giden metin, panelde gösterilecek kaynaklar) döndürür. Hata olursa metin bunu söyler."""
    gene, protein_change = gene.strip(), protein_change.strip()
    chromosome, position, clinvar_id = chromosome.strip(), position.strip(), clinvar_id.strip()
    if gene and not GENE_RE.match(gene):
        return "Invalid gene symbol; use only the gene symbol (e.g. ATP1A3).", []
    protein = short_protein(protein_change) if protein_change else None
    if protein_change and protein is None:
        protein_change = ""  # anlaşılmayan yazım: yalnızca konumla aranır
    chrom = CHROMOSOME_RE.match(chromosome)
    if not (clinvar_id.isdigit() or (gene and protein) or (chrom and position.isdigit())):
        return ("Give a ClinVar ID, or a gene with a protein change like p.Val333Asp, "
                "or a GRCh38 chromosome and position."), []

    key = (gene.upper(), protein, chrom.group(1).upper() if chrom else "", position, clinvar_id)
    cached = cache.get(key)
    if cached and time.time() - cached[0] < CACHE_SECONDS:
        return cached[1]

    try:
        ids = []
        if clinvar_id.isdigit():
            ids.append(clinvar_id)
        if gene and protein:
            hgvs = protein_change.replace("(", "").replace(")", "").replace("*", "Ter")
            ids += search(f'{gene}[gene] AND "{hgvs}"')
        if chrom and position.isdigit():
            ids += search(f"{chrom.group(1)}[chr] AND {position}[chrpos38]")
        records = summaries(list(dict.fromkeys(ids))[:MAX_IDS])
    except (httpx.HTTPError, KeyError, ValueError):
        return "ClinVar could not be reached right now. Do not guess the classification.", []

    def is_exact(record):
        if clinvar_id and record.get("uid") == clinvar_id:
            return True
        changes = [c.strip() for c in (record.get("protein_change") or "").split(",")]
        return protein is not None and protein in changes and (not gene or gene.upper() in record.get("title", "").upper())

    exact = [r for r in records if is_exact(r)][:MAX_RESULTS]
    others = [r for r in records if not is_exact(r)][:MAX_RESULTS]
    lines = []
    if exact:
        lines.append("ClinVar records for this exact variant:")
        lines += [describe(r) for r in exact]
    else:
        lines.append("No ClinVar record was found for this exact variant (it may be novel or not yet submitted).")
    if others:
        lines.append("Other ClinVar records at the same position or for a similar query (different variants, do not "
                     "apply their classification to this variant):")
        lines += [describe(r) for r in others]
    sources = [{"title": f"ClinVar: {r.get('title')}", "url": url(r)} for r in exact + others]
    result = ("\n".join(lines), sources)
    cache[key] = (time.time(), result)
    return result
