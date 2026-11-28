"""MCP server (`niyom-mcp`) — Model Context Protocol over stdio.

Implements the MCP stdio transport (JSON-RPC 2.0, newline-delimited) directly,
so the server runs with zero extra dependencies and is fully testable offline
by piping messages in. If you prefer the official SDK, `mcp` is an optional
extra and this module falls back to stdlib-only framing either way.

Tools
-----
    search_circulars   BM25 search with as_of filtering
    get_circular       one circular with metadata + relations
    amendment_chain    the causal chain around a circular
    rules_as_of        what the rules were on a given date (optionally by topic)
    whats_new          circulars issued since a date

Every tool result embeds source URLs and the disclaimer (hard rule: never
present an answer without a source link).
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

from niyom.config import DISCLAIMER
from niyom.core import Niyom

PROTOCOL_VERSION = "2025-06-18"
SERVER_INFO = {"name": "niyom", "version": "0.5.0"}

TOOLS: list[dict[str, Any]] = [
    {
        "name": "search_circulars",
        "description": (
            "Search Bangladesh Bank / BFIU circulars (BM25 full-text, Bangla + "
            "English). Returns titles, dates, departments and source URLs. "
            "Use as_of to search only circulars that existed on a given date. "
            + DISCLAIMER
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "search terms"},
                "as_of": {"type": "string",
                          "description": "YYYY-MM-DD; only circulars issued on/before"},
                "limit": {"type": "integer", "default": 10},
                "topic": {"type": "string", "description": "topic slug filter"},
                "department": {"type": "string",
                               "description": "e.g. BRPD, FEPD, BFIU"},
            },
            "required": ["query"],
        },
    },
    {
        "name": "get_circular",
        "description": (
            "Fetch one circular by id with full metadata, extracted text, "
            "topics, and its relations (with evidence). Always includes the "
            "original source URL. " + DISCLAIMER
        ),
        "inputSchema": {
            "type": "object",
            "properties": {"circular_id": {"type": "string"}},
            "required": ["circular_id"],
        },
    },
    {
        "name": "amendment_chain",
        "description": (
            "The amendment/supersession chain around a circular: what amended "
            "it and what it amended, in causal order. " + DISCLAIMER
        ),
        "inputSchema": {
            "type": "object",
            "properties": {"circular_id": {"type": "string"}},
            "required": ["circular_id"],
        },
    },
    {
        "name": "rules_as_of",
        "description": (
            "What the rules were on a given date: circulars in force as of a "
            "date, optionally filtered by topic or department. " + DISCLAIMER
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "date": {"type": "string", "description": "YYYY-MM-DD"},
                "topic": {"type": "string"},
                "department": {"type": "string"},
                "query": {"type": "string",
                          "description": "optional: narrow by search terms"},
                "limit": {"type": "integer", "default": 20},
            },
            "required": ["date"],
        },
    },
    {
        "name": "whats_new",
        "description": (
            "Circulars issued since a date (default: last 30 days), newest "
            "first. " + DISCLAIMER
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "since": {"type": "string",
                          "description": "YYYY-MM-DD (optional)"},
                "limit": {"type": "integer", "default": 20},
            },
        },
    },
]


def _sources(c: Any) -> dict[str, str]:
    return {"source_url": getattr(c, "source_url", ""),
            "pdf_url": getattr(c, "pdf_url", "")}


def call_tool(niyom: Niyom, name: str, args: dict[str, Any]) -> list[dict[str, Any]]:
    """Execute one tool; returns MCP content blocks (text)."""
    payload: Any
    if name == "search_circulars":
        hits = niyom.search(
            str(args.get("query", "")),
            as_of=str(args.get("as_of", "")),
            limit=int(args.get("limit", 10)),
            topic=str(args.get("topic", "")),
            department=str(args.get("department", "")),
        )
        payload = {
            "hits": [h.to_dict() for h in hits],
            "count": len(hits),
        }
    elif name == "get_circular":
        c = niyom.get(str(args.get("circular_id", "")))
        if c is None:
            payload = {"error": f"unknown circular: {args.get('circular_id')}"}
        else:
            rels = niyom.relations(c.id)
            payload = {
                "circular": c.to_dict(),
                "topics": niyom.db.topics_for(c.id),
                "outgoing_relations": [r.to_dict() for r in rels["outgoing"]],
                "incoming_relations": [r.to_dict() for r in rels["incoming"]],
                "status_today": niyom.status_as_of(
                    c.id, _today()
                ).to_dict(),
                **_sources(c),
            }
    elif name == "amendment_chain":
        cid = str(args.get("circular_id", ""))
        chain = niyom.chain(cid)
        entries = []
        for item_id in chain:
            c = niyom.get(item_id)
            if c:
                entries.append({
                    "id": c.id, "title": c.title, "date": c.date,
                    "status": niyom.status_as_of(item_id, _today()).status.value,
                    **_sources(c),
                })
        payload = {"chain": entries, "count": len(entries)}
    elif name == "rules_as_of":
        date = str(args.get("date", ""))
        if not date:
            payload = {"error": "date is required (YYYY-MM-DD)"}
        else:
            query = str(args.get("query", ""))
            if query:
                hits = niyom.search(
                    query, as_of=date,
                    limit=int(args.get("limit", 20)),
                    topic=str(args.get("topic", "")),
                    department=str(args.get("department", "")),
                )
                items = [
                    {"id": h.id, "title": h.title, "date": h.date,
                     "department": h.department, "source_url": h.source_url,
                     "pdf_url": h.pdf_url, "snippet": h.snippet}
                    for h in hits
                ]
            else:
                rows = niyom.as_of(
                    date, topic=str(args.get("topic", "")),
                    department=str(args.get("department", "")),
                )[: int(args.get("limit", 20))]
                items = [
                    {"id": c.id, "title": c.title, "date": c.date,
                     "department": c.department, "source_url": c.source_url,
                     "pdf_url": c.pdf_url}
                    for c in rows
                ]
            payload = {"as_of": date, "rules": items, "count": len(items)}
    elif name == "whats_new":
        since = str(args.get("since", "")) or _days_ago(int(args.get("limit", 20)))
        rows = niyom.whats_new(since, limit=int(args.get("limit", 20)))
        payload = {
            "since": since,
            "circulars": [
                {"id": c.id, "title": c.title, "date": c.date,
                 "department": c.department, "source_url": c.source_url,
                 "pdf_url": c.pdf_url}
                for c in rows
            ],
            "count": len(rows),
        }
    else:
        payload = {"error": f"unknown tool: {name}"}

    text = json.dumps(
        {"disclaimer": DISCLAIMER, "result": payload},
        ensure_ascii=False, indent=2,
    )
    return [{"type": "text", "text": text}]


def _today() -> str:
    from datetime import date

    return date.today().isoformat()


def _days_ago(n: int) -> str:
    from datetime import date, timedelta

    return (date.today() - timedelta(days=max(1, n))).isoformat()


# --- JSON-RPC stdio transport ----------------------------------------------

def handle_message(niyom: Niyom, msg: dict[str, Any]) -> dict[str, Any] | None:
    """Handle one JSON-RPC message; returns a response or None (notification)."""
    method = msg.get("method", "")
    msg_id = msg.get("id")
    if method == "initialize":
        return _ok(msg_id, {
            "protocolVersion": PROTOCOL_VERSION,
            "capabilities": {"tools": {}},
            "serverInfo": SERVER_INFO,
        })
    if method in ("notifications/initialized", "notifications/cancelled"):
        return None
    if method == "ping":
        return _ok(msg_id, {})
    if method == "tools/list":
        return _ok(msg_id, {"tools": TOOLS})
    if method == "tools/call":
        params = msg.get("params") or {}
        name = params.get("name", "")
        args = params.get("arguments") or {}
        try:
            content = call_tool(niyom, name, args)
            return _ok(msg_id, {"content": content, "isError": False})
        except Exception as exc:
            return _ok(msg_id, {
                "content": [{"type": "text", "text": f"error: {exc}"}],
                "isError": True,
            })
    if msg_id is not None:
        return {
            "jsonrpc": "2.0", "id": msg_id,
            "error": {"code": -32601, "message": f"method not found: {method}"},
        }
    return None


def _ok(msg_id: Any, result: Any) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": msg_id, "result": result}


def serve(db_path: str | Path | None = None, stdin=None, stdout=None) -> int:
    """Run the stdio server loop. Returns the exit code."""
    stdin = stdin or sys.stdin
    stdout = stdout or sys.stdout
    try:
        niyom = Niyom.load(db_path)
    except FileNotFoundError as exc:
        stdout.write(
            json.dumps({
                "jsonrpc": "2.0", "id": None,
                "error": {"code": -32000, "message": str(exc)},
            }) + "\n"
        )
        stdout.flush()
        return 1
    try:
        for line in stdin:
            line = line.strip()
            if not line:
                continue
            try:
                msg = json.loads(line)
            except json.JSONDecodeError:
                continue
            resp = handle_message(niyom, msg)
            if resp is not None:
                stdout.write(json.dumps(resp, ensure_ascii=False) + "\n")
                stdout.flush()
    finally:
        niyom.close()
    return 0


def main() -> None:
    """Console entry point for `niyom-mcp`."""
    import argparse

    parser = argparse.ArgumentParser(
        prog="niyom-mcp",
        description="MCP server for the Niyom Bangladesh Bank circulars graph",
    )
    parser.add_argument("--db", default=None, help="path to niyom.db")
    args = parser.parse_args()
    sys.exit(serve(args.db))


if __name__ == "__main__":
    main()
