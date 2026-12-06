# Variant Analysis Assistant

_Formerly "Table Extractor"._

A Chrome extension (Manifest V3) for [Varbank 2.0](https://varbank.ccg.uni-koeln.de/varbank2/) that extracts selected rows and columns from its tables as **JSON**, filters variants by the patient's phenotype (**HPO**) and lets you discuss the data with an **AI assistant** that can search the web and ask you clarifying questions.

> Not affiliated with or endorsed by the Cologne Center for Genomics (CCG). "Varbank" is used only to describe the site this tool works with.

## Features

- **Table extraction** — lists every data table on the page (jqGrid), highlights the one currently on screen, and extracts:
  - rows: selected on the site, all visible rows, or picked manually in the panel
  - columns: any subset (hidden columns available), optionally with cell links
- **Export** — download as a `.json` file or copy to the clipboard. A **Key variant columns** button selects the columns most useful for interpretation (Chr, Start, End, Ref, Alt, HGNC, ConseqClass, MutCDNA, MutProt, VarFreq, pLI, Ih_wt/het/hom and the sample genotype column).
- **HPO phenotype filter** — enter the patient's HPO terms (paste codes, search by name, or take them from Varbank's HPO box) and the whole variant table is compared with the genes' known phenotypes, entirely in your browser:
  - genes that match at least one term are kept and ranked by a phenotype score (or by variant class: LOF → SPLICE → MISSENSE),
  - genes with no known phenotype yet are kept in a separate *No HPO record* list,
  - the others are listed as *Eliminated*.
  Matching uses information content and the most informative common ancestor in the HPO tree; thresholds are adjustable in **Settings → HPO filter**. Results can be downloaded as JSON or added to the AI chat.
- **Disease-level HPO filter (Disease tab)** — the same idea, but the patient is compared with **each disease** linked to a gene separately (HPO `phenotype.hpoa` + `genes_to_disease.txt`, information content counted over diseases). A gene passes if at least one of its diseases matches; the result shows the best-fitting disease, its inheritance mode and how many of the patient's terms that one disease explains. It has its own data package, term list and thresholds (**Settings → HPO disease filter**); the gene-level HPO tab is unchanged.
- **AI assistant (agentic)** — a [LangGraph](https://langchain-ai.github.io/langgraph/) agent that decides for each message whether to
  - answer directly from your data,
  - search the web (shown as *Searching: …*, with a source list), or
  - ask you a short question first (with answer buttons).
- **Invitation only** — the AI chat needs an access key from the project owner. Table extraction works without it.
- **Side panel UI** — stays open next to the site; can also be opened in a wide window (⧉). Soft, low-glare light theme.
- **Adjustable text size** — five sizes in **Settings → Appearance**, or the **A− / A+** buttons at the top of the panel.
- **Privacy controls** — table data is sent only when you attach it; sending, a confirmation step and sample-ID columns can be controlled in Settings (see [Privacy](#privacy-and-security)).

## Architecture

```
Chrome extension (side panel)  ──HTTPS + SSE──►  Agent server (server/, Python)
                                                   FastAPI + LangGraph
                                                   ├─ LLM: Claude Haiku → Cloudflare Workers AI → Groq (fallback)
                                                   ├─ web_search: Tavily
                                                   ├─ ask_user: interrupt / resume
                                                   ├─ /hpo/version, /hpo/package: HPO data package (gene level)
                                                   └─ /hpo/disease/version, /hpo/disease/package: disease-level package
```

The extension never talks to the AI providers directly; the model and search API keys live only on the server. The server tries the providers in `PROVIDER_ORDER` and moves to the next one on quota, credit, key or connection errors; the panel shows which provider answered.
See [server/README.md](server/README.md) for running the server.

## Installation (from source)

Requirements: Node.js 22.12+, Chrome 116+, and the agent server (Python 3.11+, [uv](https://docs.astral.sh/uv/)).

```bash
npm install
```

```bash
npm run build
```

1. Open `chrome://extensions` and enable **Developer mode**.
2. Click **Load unpacked** and select the `dist/` folder.
3. Reload any open Varbank tab (content scripts are injected on page load).
4. On a Varbank page, click the extension icon to open the side panel.

The development build talks to the server at `http://localhost:8000`. For a release build, pass the server address at build time; the code and the manifest's host permission are both set from it, and `npm run package` refuses to package a build that still points to localhost:

```bash
$env:AGENT_URL="https://<your-server>"; npm run package
```

## Usage

1. Log in to Varbank and load a table (e.g. *Variants → Variation Data*). Optionally tick rows on the site.
2. **Tables** tab — choose a table, a row mode and the columns, then **Extract data**.
3. **Download JSON**, **Copy**, or **Add to chat**.
4. **HPO** tab — download the HPO data once (about 1.7 MB), add the patient's terms and click **Filter variants**. Set the Variants table's page size to 10000 on Varbank first, so that all rows are on the page.
5. **Disease** tab — the disease-level filter: download its data once (about 1.8 MB), add the terms and click **Filter variants**.
6. **Settings → AI access key** — enter the key you were given (verified against the server, stored only in this browser).
7. **Chat** tab — ask a question. Attached data is sent with it (turn on *Ask for confirmation before every data send* in Settings to review it first).

Only the page currently shown in the site's table is extracted (Varbank pages its tables on the server). Increase the page size on the site to extract more rows.

## Privacy and security

- Runs only on `https://varbank.ccg.uni-koeln.de/varbank2/*`; the icon is inactive elsewhere.
- Table cells and web search results are treated as untrusted data: never rendered as HTML, and the agent is told not to follow instructions found in them.
- AI responses are rendered as sanitized Markdown (no raw HTML, no images, `http(s)` links only).
- Table data goes to the AI only when you attach it. In **Settings** you can turn sending off, ask for confirmation before every send, or leave out sample name / ID columns.
- Web search queries are short keywords written by the agent; table rows and identifiers are not put into them.
- The server requires the access key, limits request rates and sizes, and never logs message contents or keys.
- Each conversation on the server is tied to a random install ID; deleting a chat in the extension deletes it on the server too.

- The patient's HPO terms stay in the panel's memory: they are not saved and not sent anywhere unless you add the HPO result to the chat.

See [PRIVACY.md](PRIVACY.md) for the privacy policy.

## What is sent to the AI

Each message sends only your new text (and, if attached, the table as compact tab-separated text) to the agent server. The server keeps the conversation history for the agent's memory, adds a fixed system prompt and sends as much recent history as fits the model's context to the AI provider (Claude first; Cloudflare or Groq as backups — Groq receives a shortened table because of its smaller limit). Attached data is wrapped in `<<<VARBANK_DATA` … `VARBANK_DATA>>>` markers. Page URLs, cookies and Varbank session data are never sent.

## Data sources

This product uses the Human Phenotype Ontology (version shown in the HPO tab). Find out more at http://www.human-phenotype-ontology.org

- **HPO** (`hp.obo`, `genes_to_phenotype.txt`, `phenotype.hpoa`, `genes_to_disease.txt`) — © Human Phenotype Ontology Consortium, used under the [HPO license](https://hpo.jax.org/license). The package keeps HPO's terms, names, synonyms and `is_a` relations unchanged; it only leaves out obsolete terms and fields the filter does not use, and adds computed information content values. Citation: Gargano MA et al. *The Human Phenotype Ontology in 2024: phenotypes around the world.* Nucleic Acids Res. 2024;52(D1):D1333–D1346. doi:10.1093/nar/gkad1005
- **HGNC** (`hgnc_complete_set.txt`) — gene symbols, previous symbols and Ensembl IDs, [CC0](https://www.genenames.org/about/license/). HGNC (RRID:SCR_002827).

The package is built on the server with `uv run python -m app.hpo.publish` (see [server/README.md](server/README.md)).

## Development

| Command | Description |
|---|---|
| `npm run build` | Build the extension into `dist/` |
| `npm test` | Run extension unit tests (Vitest + jsdom) |
| `npm run check:secrets` | Scan sources, server code and build output for API keys |
| `npm run package` | Test, build, scan and create the store zip in `release/` |
| `uv run pytest` (in `server/`) | Run server tests (fake LLM and search, no network) |

```
public/            manifest.json and icons
src/content/       content script: jqGrid DOM parser and change watcher
src/background/    service worker: icon rules, access key / install ID, agent server client
src/sidepanel/     React UI (Tables / HPO / Disease / Chat / Settings)
src/shared/        limits, sanitizing, redaction, message contract, HPO matching and ranking (shared/hpo/)
tests/             extension unit tests with synthetic fixtures (no real data)
server/            agent server (FastAPI + LangGraph) and its tests
scripts/           secret scan, icon generator, store packaging
```

## License

[MIT](LICENSE)
