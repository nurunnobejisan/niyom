# MCP server

`niyom-mcp` exposes the circular graph over the Model Context Protocol using
newline-delimited JSON-RPC 2.0 on **stdio**. It needs no API key and makes no
network calls; it reads the local `niyom.db` artifact.

```bash
niyom update --db data/niyom.db    # if you do not have an artifact yet
niyom-mcp --db data/niyom.db
```

Add it to Claude Desktop or Cursor as a stdio server with command `niyom-mcp`
and argument `--db /absolute/path/to/niyom.db`.

## Tools

| Tool | Arguments | Returns |
| --- | --- | --- |
| `search_circulars` | `query` (required), `as_of`, `limit`, `topic`, `department` | BM25 hits with title, date, department and source URL |
| `get_circular` | `circular_id` | Metadata, text, topics, relations with evidence, status today and source URL |
| `amendment_chain` | `circular_id` | Causal chain with status and source URLs |
| `rules_as_of` | `date` (required), `topic`, `department`, `query`, `limit` | Rules in force on that date, optionally narrowed by search |
| `whats_new` | `since`, `limit` | Circulars issued since a date, newest first |

Every tool response is a text content block containing:

```json
{"disclaimer": "Niyom is an open data project. ...", "result": {}}
```

`initialize` announces protocol version `2025-06-18` and `tools/list` publishes
the five tools above. Unknown methods return JSON-RPC error `-32601`; tool
failures return `isError: true` with a text explanation.

## Data rule

- No answer is returned without the project disclaimer and the original source
  URL where the data has one.
- Ambiguous or missing data stays explicit: an unknown id returns an `error`
  field, never an invented circular.
- Retrieval accuracy is **not measured**. The fixture-based tool tests confirm
  the contract and source links; they are not a real-world quality claim.
- Niyom is **not legal or compliance advice**. Verify against the original
  circular before relying on any result.

## Test

```bash
pytest tests/test_mcp.py -q
```

The tests use the shared in-memory database fixture and a recorded database
replica; no network, no credentials.
