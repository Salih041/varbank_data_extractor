# Table Extractor – Agent server

Python backend for the Table Extractor extension: a LangGraph agent served with FastAPI, and the HPO data package for the extension's phenotype filter.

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

## HPO data package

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

Runs 8 scenarios against the real model and Tavily (uses quota) and writes `evals/results.md`.

## Configuration

| Variable | Meaning |
|---|---|
| `GROQ_API_KEY`, `TAVILY_API_KEY` | Model and web search keys (server only) |
| `ACCESS_KEY` | Shared key the extension must send (`Authorization: Bearer …`), ≥ 12 chars |
| `GROQ_MODEL` | Groq model, default `openai/gpt-oss-120b` |
| `MAX_HISTORY_TOKENS` | History sent per model call (default 3000, for Groq's free 8K tokens/minute) |
| `DATABASE_URL` | Postgres (e.g. Neon) for conversations and the HPO package; if empty, SQLite files are used |
| `CHECKPOINT_DB`, `HPO_DB` | SQLite files used without `DATABASE_URL` (defaults `checkpoints.db`, `hpo.db`) |
| `ALLOWED_ORIGIN` | `chrome-extension://<id>` for CORS |
| `TRUST_PROXY_HEADERS` | `true` behind Cloud Run (client IP from `X-Forwarded-For`); set in the Dockerfile |

Conversations not used for 7 days are deleted automatically.

## Deploy

The `Dockerfile` targets Google Cloud Run (`gcloud run deploy --source .`), with secrets in Secret Manager and Postgres on Neon.
