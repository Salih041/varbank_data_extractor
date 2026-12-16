# Hafıza deposunun gerçek veritabanında çalıştığını denetler (server/ klasöründe):
#   uv run python -m app.memory
# DATABASE_URL verilirse Neon'da denenir. Geçici bir sohbete iki kayıt yazar, okur, arar ve siler.

import uuid

from app.knowledge.embed import embed_documents, embed_query
from app.memory import store

thread = f"check-{uuid.uuid4()}"
texts = [
    "ClinVar: ATP1A3 p.Asp801Asn is Pathogenic (criteria provided, multiple submitters, no conflicts)",
    "Web: Alternating hemiplegia of childhood - symptoms usually begin before 18 months of age",
]
vectors = embed_documents(texts)
print("veritabanı:", "Neon (DATABASE_URL)" if store.using_postgres() else store.settings.memory_db)
try:
    store.add(thread, "clinvar", texts[0], ["ATP1A3", "ATP1A3:p.Asp801Asn"], "https://www.ncbi.nlm.nih.gov/clinvar/", vectors[0])
    store.add(thread, "web", texts[1], ["ATP1A3"], "https://example.org", vectors[1])
    print("kayıt sayısı:", len(store.records(thread)))
    print("anahtar ATP1A3:p.Asp801Asn ->", [r["kind"] for r in store.by_keys(thread, ["ATP1A3:P.ASP801ASN"])])
    best = store.search(thread, embed_query("age of onset of alternating hemiplegia"), limit=1, min_score=0.6)
    print("anlam araması ->", [(r["kind"], round(r["score"], 2)) for r in best])
finally:
    store.delete_thread(thread)
print("silindikten sonra kayıt sayısı:", len(store.records(thread)))
