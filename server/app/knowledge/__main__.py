# Varbank rehberini hazırlar ve örnek bir arama yapar (server/ klasöründe):
#   uv run python -m app.knowledge                      # .env'deki veritabanıyla (DATABASE_URL boşsa bellekte)
#   uv run python -m app.knowledge "InhouseDB filter"   # kendi sorgunla

import sys

from app import knowledge
from app.knowledge import store

query = sys.argv[1] if len(sys.argv) > 1 else "caller letters in CI field"
knowledge.prepare()
print("Depo:", "Postgres (pgvector)" if store.using_postgres() else "bellek")
for result in knowledge.search(query) or []:
    print(f"{result['score']:.2f}  {result['heading']}")
