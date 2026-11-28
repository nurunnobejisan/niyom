"""Contract tests for the niyom-mcp stdio server.

Every published tool must return a source link and the disclaimer.  Tools are
called by their documented names — the old tests used names that do not exist
and passed because unknown tools also return a content block.
"""

from __future__ import annotations

import io
import json
from pathlib import Path

from niyom.config import DISCLAIMER
from niyom.core import Niyom
from niyom.mcp.server import (
    PROTOCOL_VERSION,
    TOOLS,
    call_tool,
    handle_message,
    serve,
)
from niyom.storage.db import Database

TOOL_NAMES = {
    "search_circulars",
    "get_circular",
    "amendment_chain",
    "rules_as_of",
    "whats_new",
}


def _result(niyom: Niyom, name: str, args: dict) -> dict:
    blocks = call_tool(niyom, name, args)
    assert len(blocks) == 1
    assert blocks[0]["type"] == "text"
    document = json.loads(blocks[0]["text"])
    assert document["disclaimer"] == DISCLAIMER
    return document["result"]


def test_tools_list_contract():
    assert {tool["name"] for tool in TOOLS} == TOOL_NAMES
    for tool in TOOLS:
        assert DISCLAIMER in tool["description"]
        assert tool["inputSchema"]["type"] == "object"
        assert "properties" in tool["inputSchema"]


def test_initialize_contract(populated_db):
    out = handle_message(Niyom(populated_db), {
        "jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {},
    })
    assert out is not None
    result = out["result"]
    assert result["protocolVersion"] == PROTOCOL_VERSION
    assert result["capabilities"] == {"tools": {}}
    assert result["serverInfo"]["name"] == "niyom"


def test_search_circulars_returns_sources(populated_db):
    result = _result(Niyom(populated_db), "search_circulars", {"query": "loan", "limit": 5})
    assert result["count"] > 0
    assert result["hits"][0]["id"] == "c-brpd-12-2025"
    assert result["hits"][0]["source_url"]


def test_get_circular_returns_metadata_and_sources(populated_db):
    result = _result(Niyom(populated_db), "get_circular", {
        "circular_id": "c-brpd-12-2025",
    })
    assert result["circular"]["id"] == "c-brpd-12-2025"
    assert result["source_url"]
    assert "status_today" in result
    assert isinstance(result["outgoing_relations"], list)
    assert isinstance(result["incoming_relations"], list)


def test_get_circular_unknown_is_explicit(populated_db):
    result = _result(Niyom(populated_db), "get_circular", {"circular_id": "c-missing"})
    assert "unknown circular" in result["error"]


def test_amendment_chain_has_causal_order(populated_db):
    result = _result(Niyom(populated_db), "amendment_chain", {
        "circular_id": "c-brpd-12-2025",
    })
    assert result["count"] == 2
    assert result["chain"][0]["id"] == "c-brpd-12-2025"
    assert result["chain"][1]["id"] == "c-brpd-04-2023"
    assert result["chain"][0]["source_url"]


def test_rules_as_of_requires_date_and_returns_rules(populated_db):
    niyom = Niyom(populated_db)
    missing = _result(niyom, "rules_as_of", {})
    assert "date is required" in missing["error"]
    result = _result(niyom, "rules_as_of", {"date": "2025-06-30"})
    assert result["as_of"] == "2025-06-30"
    assert result["count"] == 2
    assert any(rule["source_url"] for rule in result["rules"])


def test_rules_as_of_with_query(populated_db):
    result = _result(Niyom(populated_db), "rules_as_of", {
        "date": "2025-06-30", "query": "loan",
    })
    assert result["count"] > 0
    assert "snippet" in result["rules"][0]


def test_whats_new_returns_sources(populated_db):
    result = _result(Niyom(populated_db), "whats_new", {"since": "2024-01-01"})
    assert result["since"] == "2024-01-01"
    assert result["count"] >= 1
    assert result["circulars"][0]["source_url"]


def test_unknown_tool_is_explicit(populated_db):
    result = _result(Niyom(populated_db), "does-not-exist", {})
    assert "unknown tool" in result["error"]


def test_handle_message_tools_call_round_trip(populated_db):
    out = handle_message(Niyom(populated_db), {
        "jsonrpc": "2.0", "id": 2, "method": "tools/call",
        "params": {"name": "search_circulars", "arguments": {"query": "loan"}},
    })
    assert out is not None
    assert out["id"] == 2
    assert out["result"]["isError"] is False
    assert DISCLAIMER in out["result"]["content"][0]["text"]


def test_handle_message_unknown_method_and_notifications(populated_db):
    niyom = Niyom(populated_db)
    assert handle_message(niyom, {"method": "notifications/initialized"}) is None
    assert "result" in handle_message(niyom, {"id": 5, "method": "ping"})
    assert "result" in handle_message(niyom, {"id": 6, "method": "tools/list"})
    unknown = handle_message(niyom, {"id": 7, "method": "foo"})
    assert unknown is not None and unknown["error"]["code"] == -32601


def test_serve_stdio_round_trip(populated_db, tmp_path: Path):
    db_path = tmp_path / "mcp.db"
    db = Database(db_path)
    for circular in populated_db.all_circulars():
        db.upsert_circular(circular)
    for relation in populated_db.all_relations():
        db.insert_relation(relation)
    db.close()

    lines = [
        {"jsonrpc": "2.0", "id": 1, "method": "tools/list"},
        {"jsonrpc": "2.0", "id": 2, "method": "tools/call",
         "params": {"name": "get_circular",
                    "arguments": {"circular_id": "c-brpd-12-2025"}}},
    ]
    inp = io.StringIO("".join(json.dumps(line) + "\n" for line in lines))
    out = io.StringIO()
    assert serve(db_path, stdin=inp, stdout=out) == 0
    responses = [json.loads(line) for line in out.getvalue().splitlines()]
    assert [response["id"] for response in responses] == [1, 2]
    assert len(responses[0]["result"]["tools"]) == len(TOOL_NAMES)
    assert DISCLAIMER in responses[1]["result"]["content"][0]["text"]


def test_serve_missing_db_is_explicit(tmp_path: Path):
    out = io.StringIO()
    assert serve(tmp_path / "missing.db", stdin=io.StringIO(""), stdout=out) == 1
    assert "error" in json.loads(out.getvalue())
