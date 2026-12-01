# Niyom — নিয়ম

> **Niyom (নিয়ম) — Bangladesh Bank circulars, as a living knowledge graph.**

[![CI](https://github.com/nurunnobejisan/niyom/actions/workflows/ci.yml/badge.svg)](https://github.com/nurunnobejisan/niyom/actions/workflows/ci.yml)
[![Python 3.10–3.13](https://img.shields.io/badge/python-3.10%E2%80%933.13-blue)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/code%20license-MIT-green)](LICENSE)
[![Data license: CC BY 4.0 (pending)](https://img.shields.io/badge/data%20license-CC%20BY%204.0%20(pending)-orange)](LICENSE-DATA)

An open, **time-aware** knowledge graph of Bangladesh Bank (BB) and BFIU
circulars. It answers questions like:

- *What is the rule on X **today**?*
- *What was it on **30 June 2025**?*
- ***Which circulars amended this one?***

…with every answer linked back to its original source.

> ⚠️ **Disclaimer: Niyom is NOT legal or compliance advice.** It is an open
> research dataset built from public documents. Always verify against the
> original circular at its source URL before relying on anything you find
> here. Every result Niyom returns carries this disclaimer and the source
> link.

**Problem:** Bangladesh Bank circulars amend and repeal earlier ones; answering “what is the rule today?” means tracing PDFs in Bangla and English by hand.

**Quickstart:**
```bash
uv venv --python 3.12 .venv && uv pip install -e ".[dev]"
niyom update --pages 5 --pdfs 50
niyom search "loan rescheduling" --as-of 2025-06-30
```

**Demo:** a `niyom search --as-of` terminal capture will be added here.

**Example:** `niyom status_as_of("c-brpd-12-2025", "2026-11-28")` returns the status plus amendment chain. Retrieval accuracy: **not measured yet**.

## Why

Bangladesh Bank publishes circulars as listing pages with PDF downloads
([bb.org.bd/en/index.php/mediaroom/circular](https://www.bb.org.bd/en/index.php/mediaroom/circular) —
verified live 2026-11-28: a table of Date/Title/English/Bangla, with many rows
showing **"Not Available"** for English and only a Bangla download). Circulars
constantly **amend, supersede, or repeal** earlier ones (*"in partial
modification of…"*, *"সংশোধন"*, *"রহিত"*). Compliance staff trace these chains
by hand, across two languages, in scanned and legacy-encoded PDFs.

**As of 2026-11-28 we found no open, amendment-aware Bangladesh Bank circular
dataset or graph.** (We never claim 100% uniqueness — if you know of one,
[tell us](https://github.com/nurunnobejisan/niyom/issues).)

### Verified related work

| Project | What it does | How Niyom differs |
|---|---|---|
| [Ramisa-16/bangladesh-bank-pdf-scraper](https://github.com/Ramisa-16/bangladesh-bank-pdf-scraper) | BB PDF crawl + text extraction pipeline **only** | Niyom adds a metadata graph, amendment relations, time-aware queries, an API and an MCP server |
| [opnsrcntrbtrian/sebi-circulars](https://huggingface.co/opnsrcntrbtrian/sebi-circulars) (HF) | Indian SEBI circulars with lineage/supersession configs | Different regulator/country — but a great **structural precedent** for our schema, which we cite |
| [imsovikde/rbi-doc-mcp](https://github.com/imsovikde/rbi-doc-mcp) | RBI (India) documents MCP server | Different country/regulator |
| [CPEBD Circular Hub](https://cpebd.com/circulars) | Human-curated browsable list linking to originals | No graph, no API, no time-awareness |
| [jnorthrup/justicedao__ipfs_bangladesh_laws_ir](https://huggingface.co/jnorthrup/justicedao__ipfs_bangladesh_laws_ir) + Bangladesh law MCP servers | Acts/laws | Laws, not central-bank circulars |
| [TIDE, arXiv 2608.08512](https://arxiv.org/abs/2608.08512) | Bangladesh customs temporal-QA benchmark | Time-aware version resolution precedent; different corpus |
| LegalRAG | Bangladesh Police Gazettes | Different document class |

## Architecture & Data Flow

```mermaid
flowchart LR
    BB["BB / BFIU Circular Pages"] --> CRAWL["Polite Crawler + PDF Cache"]
    CRAWL --> EXT["Encoding Detector (Unicode/Bijoy/OCR)"]
    EXT --> REL["Metadata & Relation Extractor (amend/supersede/repeal)"]
    REL --> DB["SQLite + FTS5 Knowledge Graph (niyom.db)"]
    DB --> CLI["niyom CLI & Static Site"]
    DB --> API["FastAPI REST API (Lambda/Uvicorn)"]
    DB --> MCP["niyom-mcp (stdio JSON-RPC 2.0)"]
```

- **Python library** — `Niyom.load()`, `search()`, `status_as_of()`, `chain()`
- **CLI** — `niyom update | search | show | chain | as-of | whats-new | review`
- **REST API** — read-only FastAPI, deployable to AWS Lambda (Mangum)
- **MCP server** — `niyom-mcp` with 5 tools for Claude Desktop / Cursor
- **Static site** — search, per-circular timelines, topic pages, weekly digest,
  বাংলা/English toggle (GitHub Pages)
- **One portable artifact** — `niyom.db` (SQLite + FTS5), plus JSONL/Parquet/
  GraphML exports

## MCP Server Setup (`niyom-mcp`)

The stdio MCP server (`niyom/mcp/server.py`) implements JSON-RPC 2.0 over stdio and works offline against `niyom.db`.

| Tool | Purpose |
| --- | --- |
| `search_circulars` | BM25 full-text search (Bangla + English) with optional `as_of`, `topic`, and `department` filters |
| `get_circular` | Full metadata, extracted text, topics, incoming/outgoing relations, and today's status |
| `amendment_chain` | Causal amendment/supersession chain around a circular |
| `rules_as_of` | Circulars in force on a given `YYYY-MM-DD` date |
| `whats_new` | Circulars issued since a date |

Example Claude Desktop / Cursor MCP configuration:

```json
{
  "mcpServers": {
    "niyom": {
      "command": "niyom-mcp",
      "args": ["--db", "/path/to/niyom/data/niyom.db"]
    }
  }
}
```

## REST API Endpoints (`niyom/api/app.py`)

Every response wraps `{"disclaimer": "...", "data": ...}` with source URLs preserved.

| Endpoint | Description |
| --- | --- |
| `GET /health` | Service status and version |
| `GET /stats` | Corpus and relation counts |
| `GET /search?q=...&as_of=...` | BM25 search with optional date/department/topic filters |
| `GET /circulars/{id}` | Circular metadata, extracted text, and topics |
| `GET /circulars/{id}/relations` | Outgoing and incoming amendment/reference edges |
| `GET /circulars/{id}/status?date=YYYY-MM-DD` | Effective status as of `date` |
| `GET /circulars/{id}/chain` | Causal amendment chain |
| `GET /as-of/{date}` | Active circulars on `date` |
| `GET /whats-new?since=YYYY-MM-DD` | Recent circulars issued since `since` |
| `GET /topics` & `GET /topics/{slug}` | Canonical bilingual topics and circulars |

## Graph & Storage Schema (`niyom/storage/db.py`)

| Table / Virtual Table | Role |
| --- | --- |
| `circulars` | Node table: `id`, `title`, `title_bn`, `title_en`, `number`, `date`, `department`, `doc_type`, `source_url`, `pdf_url`, `content_hash`, `text`, `quality` |
| `relations` | Directed edge table: `source_id`, `relation`, `target_ref`, `target_id`, `evidence`, `confidence`, `method`, `effective_date` |
| `topics` & `circular_topics` | Canonical bilingual topic slugs and m:n circular mappings |
| `circulars_fts` | SQLite FTS5 external-content BM25 index over `title` and `text` |

## Install

```bash
uv venv --python 3.12 .venv
uv pip install -e ".[dev]"          # library + dev tools
uv pip install -e ".[ocr]"          # + tesseract OCR (optional)
uv pip install -e ".[embeddings]"   # + hybrid search (optional)
uv pip install -e ".[parquet]"      # + parquet export (optional)
uv pip install -e ".[lambda]"       # + Mangum for AWS Lambda (optional)

uv run pytest                       # test suite (offline, ≥85% coverage)
```

## Quick start

```bash
# 1. Build the database (incremental; honours robots.txt, ≥3 s between requests)
niyom update --pages 5 --pdfs 50

# 2. Search, with a time machine
niyom search "loan rescheduling" --as-of 2025-06-30
niyom show c-brpd-12-2025
niyom chain c-brpd-12-2025
niyom as-of 2025-06-30 --topic aml-cft
niyom whats-new --since 2026-11-01
```

```python
from niyom import Niyom

n = Niyom.load()
hits = n.search("loan rescheduling", as_of="2025-06-30")
status = n.status_as_of("c-brpd-12-2025", "2026-11-28")  # in_force | amended | ...
print(status.status, status.chain)
```

```bash
# MCP server (add to Claude Desktop / Cursor — see docs/mcp.md)
niyom-mcp --db data/niyom.db
```

```bash
# REST API
uvicorn niyom.api.app:app --port 8000
# → http://localhost:8000/docs
```

## Data & ethics

Read **[DATA_STATEMENT.md](DATA_STATEMENT.md)** in full. Highlights:

- **No PDFs in git.** We store metadata, source URLs, extracted text, content
  hashes — never the PDFs themselves. `data/` (raw cache) is gitignored.
- **Polite crawling.** robots.txt is checked and honoured; ≥1 request / 3 s;
  a descriptive User-Agent with a contact email; everything is cached so no
  response is fetched twice.
- **Government publications.** See the redistribution memo in
  [docs/legal/](docs/legal/) before publishing extracted text anywhere.
- **No secrets, no employer/client data.** Only public BB/BFIU documents.

### Takedown / contact

Something here shouldn't be — wrong metadata, a document you believe shouldn't
be indexed, or a copyright concern? Email
**CONTACT_EMAIL_TODO@example.com** or open a
[GitHub issue](https://github.com/nurunnobejisan/niyom/issues) with the label
`data`. We will remove or correct it promptly. To request removal of a whole
class of documents, mark the subject `[TAKEDOWN]`.

## Repository layout

See [PLAN.md](PLAN.md) for the full design (gap analysis, data model,
evaluation plan, milestones, decision log). Layout:

```
niyom/            the Python package (crawl, extract, metadata, relations,
                  graph, topics, search, storage, api, mcp, cli, sitegen)
site/             static site generator → GitHub Pages
tests/            fixtures + gold set (offline; network tests are marked)
docs/             mkdocs-material: architecture, data model, evaluation,
                  MCP usage, API
launch/           launch kit (blog, LinkedIn, Show HN, registry submission)
review/           human relation-review queue
digests/          weekly bilingual digests
data/             RAW CACHE — gitignored, never committed
```

## Ecosystem

Part of the [`nurunnobejisan`](https://github.com/nurunnobejisan/nurunnobejisan) Bangla AI Stack:

- [`BanglaTau`](https://github.com/nurunnobejisan/BanglaTau) — Executable tool-calling benchmark for Bangla/Banglish agents
- [`banglish-normalizer`](https://github.com/nurunnobejisan/banglish-normalizer) — Detection, transliteration, and normalization for Banglish & Bangla text
- [`lambda-afterwork`](https://github.com/nurunnobejisan/lambda-afterwork) — Post-response background execution & AST checker for AWS Lambda
- [`SEO-Studio`](https://github.com/nurunnobejisan/SEO-Studio) — Universal SEO & GEO auditing web app and Chrome MV3 extension

## Contributing

Read [CONTRIBUTING.md](CONTRIBUTING.md) (বাংলা: [CONTRIBUTING.bn.md](CONTRIBUTING.bn.md)) or browse [open `good first issue`s](https://github.com/nurunnobejisan/niyom/labels/good%20first%20issue) (`#1 Verify 20 relations manually`, `#2 Add topic keywords`, improve regex patterns, translate docs, or add an OCR fixture).

## Citation

```bibtex
@software{niyom2026,
  author  = {Jisan, Nurunnobe},
  title   = {Niyom: an open, time-aware knowledge graph of Bangladesh Bank circulars},
  year    = {2026},
  url     = {https://github.com/nurunnobejisan/niyom},
  license = {MIT}
}
```

See [CITATION.cff](CITATION.cff).

---

**Built with ❤️ in Dhaka, Bangladesh 🇧🇩 · by
[Nurunnobe Jisan](https://github.com/nurunnobejisan) · part of the
[Bangla AI Stack](https://github.com/nurunnobejisan) series.**

Contact: [LinkedIn](https://www.linkedin.com/in/nurunnobe/) · [X](https://twitter.com/nurunnobejisan) · [Facebook](https://www.facebook.com/nurunnobejisan) · [Instagram](https://www.instagram.com/nurunnobejisan/) · [Fiverr](https://www.fiverr.com/nurunnobejisan)

*নিয়ম (Niyom) — বাংলাদেশ ব্যাংকের সার্কুলার, একটি জীবন্ত নলেজ গ্রাফ হিসেবে।*
