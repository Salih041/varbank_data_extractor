# Bilgi kaynağının arama eval'i: her sorgu için beklenen parça ilk 3 sonuçta mı? LLM kullanmaz, ücretsizdir.
# Çalıştırma (server/ klasöründe):
#   uv run python -m evals.retrieval_eval
#   uv run python -m evals.retrieval_eval --model sentence-transformers/all-MiniLM-L6-v2   # başka modelle karşılaştırma
# Sorgular, modelin araca yazacağı gibi kısa ve İngilizce. Sondaki Türkçe sorgular yalnızca bilgi için.

import argparse
import os

parser = argparse.ArgumentParser()
parser.add_argument("--model", help="embedding modeli (varsayılan: ayarlardaki)")
args = parser.parse_args()
if args.model:
    os.environ["EMBEDDING_MODEL"] = args.model
os.environ["DATABASE_URL"] = ""  # her zaman bellekte; Neon'a yazılmaz

from app import knowledge
from app.config import settings

# (sorgu, beklenen parça başlığında geçen metin)
CASES = [
    ("VarFreq meaning", "frequency (VarFreq"),
    ("how common is the variant in the general population", "frequency (VarFreq"),
    ("in-house frequency of a variant in Cologne samples", "frequency (VarFreq"),
    ("what is pLI", "pLI"),
    ("ClinVar ID in VarInfo", "VarInfo"),
    ("OMIM inheritance mode recessive dominant brackets", "OMIM and Orphanet"),
    ("MedPred score meaning", "MedPred, Prediction and CADD"),
    ("CADD Phred threshold", "MedPred, Prediction and CADD"),
    ("prediction tool letters colored string", "tools and their letters"),
    ("GT 0/1 heterozygous ARF read depth", "GT, AF/ARF"),
    ("caller letters in CI field", "CI, CO and caller letters"),
    ("empty sample cell meaning", "empty cells"),
    ("QURUM flag in genotype", "empty cells"),
    ("de novo probability filter", "de novo probability"),
    ("DNM PPDNM genotype field", "de novo, ROH and CNV values"),
    ("allele read frequency filter heterozygous range", "allele read frequency"),
    ("genetic model presets recessive consanguine", "genetic model preset"),
    ("gnomAD maximum population allele frequency filter", "population frequency in gnomAD"),
    ("InhouseDB filter artifacts", "InhouseDB frequency"),
    ("splice site score change percent", "Splicing filters"),
    ("START_GAIN consequence", "Translation start"),
    ("STOP_GAIN FRAMESHIFT consequence types", "Consequence types (coding"),
    ("ConseqClass LOF definition", "ConseqClass"),
    ("BrdA gene burden column", "group counts"),
    ("Phenomizer HPO terms Phen-P", "Phenomizer"),
    ("one variant in several rows transcripts", "how the Variation Data table works"),
    ("MutPos CDS INT notation", "MutPos"),
    ("Freemix contamination", "read and library columns"),
    ("Gender prediction from chrY", "Gender and DeNovo"),
    ("ROH_SUM consanguinity", "homozygosity and ratio columns"),
    ("coverage Cov 20x", "coverage columns"),
    ("strand bias FS MQ VQSLOD", "GATK quality values"),
    ("sample column header PRID SID AID", "header and format"),
    ("kinship page", "Other Varbank pages"),
]
TURKISH = [
    ("Varyant toplumda ne kadar yaygın?", "frequency (VarFreq"),
    ("Boş numune hücresi ne demek?", "empty cells"),
]
UNRELATED = ["capital city of France", "how to bake bread", "weather tomorrow"]


def check(cases):
    hits = 0
    for query, expected in cases:
        results = knowledge.store.search(knowledge.embed.embed_query(query), 3)
        found = [r["heading"] for r in results]
        ok = any(expected in heading for heading in found)
        hits += ok
        mark = "OK  " if ok else "MISS"
        print(f"{mark} {results[0]['score']:.2f} {query!r} -> {found[0][:60]}")
    return hits


def main():
    knowledge.prepare()
    print("model:", settings.embedding_model, "\n")
    hits = check(CASES)
    print(f"\nİngilizce: {hits}/{len(CASES)} ({hits / len(CASES):.0%}) ilk 3'te\n")
    turkish = check(TURKISH)
    print(f"\nTürkçe (bilgi için): {turkish}/{len(TURKISH)}\n")
    for query in UNRELATED:
        top = knowledge.store.search(knowledge.embed.embed_query(query), 1)[0]
        print(f"ilgisiz {top['score']:.2f} {query!r} -> {top['heading'][:60]}")


main()
