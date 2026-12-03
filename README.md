# Niyom — নিয়ম

[![CI](https://github.com/nurunnobejisan/niyom/actions/workflows/ci.yml/badge.svg)](https://github.com/nurunnobejisan/niyom/actions/workflows/ci.yml)
[![Python 3.10–3.13](https://img.shields.io/badge/python-3.10%E2%80%933.13-blue)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/code%20license-MIT-green)](LICENSE)
[![Data license: CC BY 4.0 (pending)](https://img.shields.io/badge/data%20license-CC%20BY%204.0%20(pending)-orange)](LICENSE-DATA)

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

---

## 🚀 Quick Start

### Using the UV tool (recommended)

```bash
# 1. Create venv and install
uv venv --python 3.12 .venv && uv pip install -e ".[dev]"

# 2. Update the knowledge graph (incremental crawl)
niyom update --pages 5 --pdfs 50

# 3. Search with time-awareness
niyom search "loan rescheduling" --as-of 2025-06-30

# 4. Show a specific circular
niyom show c-brpd-12-2025

# 5. Check the amendment chain
niyom chain c-brpd-12-2025

# 6. See what's active on a date
niyom as-of 2025-06-30 --topic aml-cft

# 7. See recent circulars
niyom whats-new --since 2026-11-01
```

### Using the REST API

```bash
# Health check
curl http://localhost:8000/health

# Search via API
curl "http://localhost:8000/search?q=loan%20rescheduling&as_of=2025-06-30"

# Get a specific circular
curl http://localhost:8000/circulars/c-brpd-12-2025
```

---

## 📧 Email Notification Setup (SMTP)

Configure in `.env` (see `.env.example`):

```env
NIYOM_CONTACT_EMAIL=your_email@example.com
```

Niyom uses a polite User-Agent with contact email for BB scraping. Email
notifications are sent for significant updates to the knowledge graph.

You can test your SMTP connection:

```bash
uv run python -c "
from niyom.config import USER_AGENT
print(User-Agent)"
```

---

## ⛔ Eligibility pre-check (adapted from job-automation)

Before considering a new circular match, niyom can optionally read the
associated application/form requirements (where available). This is necessary
because BB circulars use legacy Bijoy encoding and cannot be parsed reliably.

- It **never fills or submits** forms. It only navigates to the form, reads the
  education dropdowns and requirement notices, then closes the page.
- If a hard restriction is found, the circular is marked with an **eligibility
  warning** instead of a normal update. It states the exact requirement and
  includes a **Verify the form** link.
- Current checks:
  - **Legacy encoding detection** — e.g. Bijoy-encoded PDFs that fail Unicode conversion
  - **Ambiguous amendment status** — when a circular partially modifies rather than replaces
- If the form cannot be reached (portal error, unknown layout), the check returns
  `unknown` and the normal update continues. No guess is made.
- The eligibility result is saved in the knowledge graph; the dashboard shows a
  **CHECK REQUIREMENTS** badge and a **Warning Sent** status.
- Disable the check with `ELIGIBILITY_CHECK=0` in `.env`.

The check runs only in the GitHub Actions scheduled scan, not in the local
developer runner.

---

## 🛠️ CLI Commands

```bash
# Update the knowledge graph (incremental; honours robots.txt, ≥3 s between requests)
niyom update --pages 5 --pdfs 50

# Search, with a time machine
niyom search "loan rescheduling" --as-of 2025-06-30
niyom show c-brpd-12-2025
niyom chain c-brpd-12-2025
niyom as-of 2025-06-30 --topic aml-cft
niyom whats-new --since 2026-11-01

# CLI (typer-based)
niyom --help
```

---

## � Bangladesh Bank portal notes (adapted from job-automation)

The BB e-recruitment portal sits behind an F5 anti-bot layer that answers
requests from cloud/datacenter IP ranges (GitHub Actions runners, Cloudflare,
AWS, ...) with an image CAPTCHA instead of the job list — even when the request
comes from Bangladesh. Only real Bangladeshi residential connections receive
the actual content, so the GitHub cron alone cannot reliably scan this portal.

That is why BB scanning runs **from your own PC** (a Bangladeshi connection):

```bash
# BB portal only (Teletalk keeps running on the GitHub cron).
# Sends the same email alerts for new keyword matches and updates data files.
niyom update --bb-only
```

On Windows this is wired up as the Scheduled Task, which runs
`scripts/bb-local-run.ps1` every 6 hours, logs to
`data/bb-local-run.log`, and pushes the updated data files back to GitHub so
the dashboard stays current and the GitHub cron won't double-alert.

Recreate or move the task (adjust the repo path):

```powershell
$repo = "C:\Users\toufi_qicjadj\niyom"
$action = New-ScheduledTaskAction -Execute "powershell.exe" -Argument "-NoProfile -ExecutionPolicy Bypass -File `"$repo\scripts\bb-local-run.ps1`""
$trigger = New-ScheduledTaskTrigger -Once -At "05:45" -RepetitionInterval (New-TimeSpan -Hours 6)
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit (New-TimeSpan -Minutes 30)
Register-ScheduledTask -TaskName "BB Portal Job Scan" -Action $action -Trigger $trigger -Settings $settings
```

Remove it with: `Unregister-ScheduledTask -TaskName "BB Portal Job Scan" -Confirm:$false`

Optional (advanced): if you ever get a Bangladeshi residential proxy, set
`BB_PROXY_URL=http://user:pass@host:port` in `.env` (and/or as the
`BB_PROXY_URL` GitHub secret) and the GitHub cron will scan BB directly too.

---

## 📚 Architecture & Data Flow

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

---

## 🔌 MCP Server Setup (`niyom-mcp`)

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

---

## 🌐 REST API Endpoints (`niyom/api/app.py`)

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

---

## 📄 Data & Ethics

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

---

## 📦 Install

```bash
# Core install (library + dev tools)
uv venv --python 3.12 .venv
uv pip install -e ".[dev]"          # library + dev tools
uv pip install -e ".[ocr]"          # + tesseract OCR (optional)
uv pip install -e ".[embeddings]"   # + hybrid search (optional)
uv pip install -e ".[parquet]"      # + parquet export (optional)
uv pip install -e ".[lambda]"       # + Mangum for AWS Lambda (optional)

# Test suite (offline; network tests are marked)
uv run pytest                       # ≥85% coverage
```

---

## 📁 Repository layout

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

---

## 🌐 Ecosystem

Part of the [`nurunnobejisan`](https://github.com/nurunnobejisan/nurunnobejisan) Bangla AI Stack:

- [`BanglaTau`](https://github.com/nurunnobejisan/BanglaTau) — Executable tool-calling benchmark for Bangla/Banglish agents
- [`banglish-normalizer`](https://github.com/nurunnobejisan/banglish-normalizer) — Detection, transliteration, and normalization for Banglish & Bangla text
- [`lambda-afterwork`](https://github.com/nurunnobejisan/lambda-afterwork) — Post-response background execution & AST checker for AWS Lambda
- [`SEO-Studio`](https://github.com/nurunnobejisan/SEO-Studio) — Universal SEO & GEO auditing web app and Chrome MV3 extension

---

## 👣 Contributing

Read [CONTRIBUTING.md](CONTRIBUTING.md) (বাংলা: [CONTRIBUTING.bn.md](CONTRIBUTING.bn.md)) or browse
[open `good first issue`s](https://github.com/nurunnobejisan/niyom/labels/good%20first%20issue) (`#1 Verify 20 relations manually`, `#2 Add topic keywords`, improve regex patterns, translate docs, or add an OCR fixture).

---

## 📚 Citation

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

*নিয়ম (Niyom) — বাংলাদেশ ব্যাংকের সার্কুলার, একটি জীবন্ত নলেজ গ্রাফ হিসেবে。*

