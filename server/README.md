# Variant Analysis Assistant – Agent server

Python backend for the Variant Analysis Assistant extension: a LangGraph agent served with FastAPI, and the HPO data package for the extension's phenotype filter.

## Requirements

- Python 3.11+
- [uv](https://docs.astral.sh/uv/) (package and virtual-environment manager)

## Run locally

```bash
cd server
uv sync
uv run uvicorn app.main:app --reload
```

- Health check: <http://localhost:8000/health>
- Interactive API docs: <http://localhost:8000/docs>

Copy `.env.example` to `.env` and fill in the keys first (`ACCESS_KEY` must be at least 12 characters).

## Endpoints

| Endpoint | Key needed | Purpose |
|---|---|---|
| `GET /health` | no | Liveness check |
| `GET /auth/check` | yes | Verifies the access key before the extension saves it |
| `POST /chat` | yes | Agent chat, streamed as server-sent events |
| `DELETE /threads/{id}` | yes | Deletes a conversation |
| `GET /hpo/version` | no | Latest HPO package: `{version, createdAt, sizeBytes}`, 404 if none |
| `GET /hpo/package` | no | The package as gzip-compressed JSON; 10 downloads per IP per hour |
| `GET /hpo/disease/version` | no | Latest disease-level package (Disease tab), 404 if none |
| `GET /hpo/disease/package` | no | The disease-level package as gzip-compressed JSON (same download limit) |

## Varbank guide (RAG)

`knowledge/varbank_guide.md` is a guide to Varbank 2.0 based on Varbank's own help texts; every `## ` section is one chunk and names its source. At startup the chunks are embedded with a local fastembed model and stored in Postgres with pgvector (`knowledge_chunks`), or in memory without `DATABASE_URL`. They are rebuilt only when the file or the model changes. The agent's `varbank_docs_search` tool returns the closest sections.

```bash
uv run python -m app.knowledge "InhouseDB filter"   # prepare and run a sample search
uv run python -m evals.retrieval_eval               # free retrieval check: expected section in the top 3
```

## Conversation memory

Facts learned during a conversation are kept in a per-conversation vector store (`app/memory/`), so the agent does not search or ask again for something it already found.

- **What is saved (rule-based, no LLM call):** after each tool step the `remember` node saves `clinvar_lookup` results, each `web_search` result and `ask_user` answers. Other tools, tables and the model's own conclusions are not saved.
- **Where:** `chat_memory` table in Postgres with pgvector (`DATABASE_URL`), or the SQLite file `MEMORY_DB` (default `memory.db`) without it. Each record has exact keys (gene, `GENE:p.Change`, HPO, ClinVar, OMIM) and an English text embedded with the same local model as the guide.
- **How it is used:** the `recall` node adds the last `ask_user` answers and records matching the question's keys to the latest user message (only for that request; up to ~2000 tokens for Claude, 1500 Cloudflare, 300 Groq; text already in the history is not repeated). `web_search` and `clinvar_lookup` return a remembered result instead of calling Tavily/NCBI again for the same query. The `memory_search` tool does a semantic search (pgvector) with an English query.
- **Lifetime:** deleted together with the conversation (7-day cleanup or `DELETE /threads/{id}`).
- **Check the store against a database:** `uv run python -m app.memory` (writes, reads, searches and deletes a temporary conversation).
- **Measure:** `uv run python -m evals.memory_scenario [--provider claude] [--trigger 1500] [--no-memory]` appends to `evals/memory_results.md`.

## HPO data packages

There are two packages, stored in separate tables:

- gene level (`hpo_package`, HPO tab): from `genes_to_phenotype.txt`, information content over genes;
- disease level (`hpo_disease_package`, Disease tab, `app/hpo/disease_build.py`): from `phenotype.hpoa` (NOT rows skipped, aspect P = phenotype, aspect I = inheritance) and `genes_to_disease.txt` (all association types), information content over all diseases with phenotypes. Follows the reference script `hpo_veri_uret_hastalik.py` from the specification.

`publish` builds and saves both.

The package is built from `hp.obo` and `genes_to_phenotype.txt` (latest HPO release on GitHub) and `hgnc_complete_set.txt` (HGNC), and stored in the `hpo_package` table (the last two versions are kept). Run this on your own computer, not on the server:

```bash
uv run python -m app.hpo.publish            # downloads the files, builds the package, saves it
uv run python -m app.hpo.publish --force    # rebuild even if the version is unchanged
uv run python -m app.hpo.publish --from DIR # use files already in DIR, no download
```

Without `DATABASE_URL` it writes to the SQLite file `HPO_DB` (default `hpo.db`); with `DATABASE_URL` set it writes to Postgres (Neon), where the deployed server reads it. There is no automatic update: run `publish` again when HPO makes a new release.

## Tests and evaluation

```bash
uv run pytest
```

Unit tests use a fake LLM and fake search (no network, no quota).

```bash
uv run python -m evals.run_evals
```

Runs 34 scenarios against the real model and Tavily (uses quota) and writes `evals/results_<provider>.md`. `--provider claude` uses only Claude (spends credit); `--only <text>` runs matching scenarios.

## Configuration

| Variable | Meaning |
|---|---|
| `PROVIDER_ORDER` | Providers tried in order; ones without a key are skipped. Default `cloudflare,groq` (no Claude, so local runs never spend Claude credit); production `claude,cloudflare,groq` |
| `ANTHROPIC_API_KEY`, `ANTHROPIC_MODEL`, `ANTHROPIC_EFFORT` | Claude (default `claude-haiku-5-5`, effort `medium`) |
| `CLOUDFLARE_ACCOUNT_ID`, `CLOUDFLARE_API_TOKEN`, `CLOUDFLARE_MODEL` | Cloudflare Workers AI (default `@cf/openai/gpt-oss-120b`) |
| `GROQ_API_KEY`, `GROQ_MODEL` | Groq (default `openai/gpt-oss-120b`); attached tables are shortened to 6,000 characters for Groq |
| `TAVILY_API_KEY` | Web search key |
| `NCBI_API_KEY` | Optional NCBI key for ClinVar lookups (10 instead of 3 requests per second) |
| `EMBEDDING_MODEL`, `EMBEDDING_CACHE_DIR` | Local fastembed model for the Varbank guide (default `BAAI/bge-small-en-v1.5`); the Docker image downloads it to `/app/models` |
| `ACCESS_KEY` | Shared key the extension must send (`Authorization: Bearer …`), ≥ 12 chars |
| `MAX_HISTORY_TOKENS`, `CLOUDFLARE_MAX_HISTORY_TOKENS`, `CLAUDE_MAX_HISTORY_TOKENS` | History sent per model call (defaults 3000 for Groq's free 8K tokens/minute, 16000, 80000) |
| `SUMMARY_TRIGGER_TOKENS`, `CLAUDE_SUMMARY_TRIGGER_TOKENS` | When the conversation (without the latest table) passes this many tokens, older messages are replaced by a summary. The first provider in `PROVIDER_ORDER` decides which one applies (defaults 14000, and 50000 when Claude is first) |
| `CLAUDE_MONTHLY_BUDGET_USD` | Claude budget; when the estimated spending this month passes 80%, a warning is logged (default 40). `uv run python -m app.usage` prints this month's usage |
| `USAGE_DB` | SQLite file for the usage log without `DATABASE_URL` (default `usage.db`) |
| `MEMORY_ENABLED`, `MEMORY_DB` | Conversation memory on/off (default `true`; `false` also hides `memory_search`) and its SQLite file without `DATABASE_URL` (default `memory.db`) |
| `DATABASE_URL` | Postgres (e.g. Neon) for conversations and the HPO package; if empty, SQLite files are used |
| `CHECKPOINT_DB`, `HPO_DB` | SQLite files used without `DATABASE_URL` (defaults `checkpoints.db`, `hpo.db`) |
| `ALLOWED_ORIGIN` | `chrome-extension://<id>` for CORS |
| `TRUST_PROXY_HEADERS` | `true` behind Cloud Run (client IP from `X-Forwarded-For`); set in the Dockerfile |

Conversations not used for 7 days are deleted automatically.

## Deploy

The `Dockerfile` targets Google Cloud Run (`gcloud run deploy --source .`), with secrets in Secret Manager and Postgres on Neon.
