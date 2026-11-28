from __future__ import annotations

from niyom.core import Niyom
from niyom.mcp.server import _days_ago, _sources, _today, call_tool, handle_message


def test_mcp_sources(populated_db):
    populated_db = Niyom(populated_db)
    s = _sources(populated_db)
    assert isinstance(s, dict)


def test_mcp_call_tool_search(populated_db):
    n = Niyom(populated_db)
    res = call_tool(n, "search", {"query": "loan", "limit": 5})
    assert isinstance(res, list)


def test_mcp_call_tool_get(populated_db):
    n = Niyom(populated_db)
    res = call_tool(n, "get_circular", {"id": "c-brpd-12-2025"})
    assert isinstance(res, list)


def test_mcp_call_tool_status(populated_db):
    n = Niyom(populated_db)
    res = call_tool(n, "status_as_of", {"id": "c-brpd-12-2025", "date": "2025-06-30"})
    assert isinstance(res, list)


def test_mcp_call_tool_chain(populated_db):
    n = Niyom(populated_db)
    res = call_tool(n, "chain", {"id": "c-brpd-12-2025"})
    assert isinstance(res, list)


def test_mcp_call_tool_whats_new(populated_db):
    n = Niyom(populated_db)
    res = call_tool(n, "whats_new", {"since": "2024-01-01"})
    assert isinstance(res, list)


def test_mcp_call_tool_unknown(populated_db):
    n = Niyom(populated_db)
    res = call_tool(n, "nope", {})
    assert isinstance(res, list)


def test_mcp_handle_message(populated_db):
    msg = {"jsonrpc": "2.0", "id": 1, "method": "tools/list"}
    n = Niyom(populated_db)
    out = handle_message(n, msg)
    assert isinstance(out, (dict, type(None)))


def test_mcp_handle_message_call(populated_db):
    msg = {"jsonrpc": "2.0", "id": 2, "method": "tools/call",
           "params": {"name": "search", "arguments": {"query": "loan"}}}
    n = Niyom(populated_db)
    out = handle_message(n, msg)
    assert isinstance(out, (dict, type(None)))


def test_today_days_ago():
    assert isinstance(_today(), str)
    assert isinstance(_days_ago(3), str)


def test_mcp_serve_io(populated_db, tmp_path):
    import io
    db_path = tmp_path / "t.db"
    from niyom.storage.db import Database
    db = Database(db_path)
    for c in populated_db.all_circulars():
        db.upsert_circular(c)
    for r in populated_db.all_relations():
        db.insert_relation(r)
    db.close()
    inp = io.StringIO('{"jsonrpc":"2.0","id":1,"method":"tools/list"}\n')
    out = io.StringIO()
    rc = __import__("niyom.mcp.server", fromlist=["serve"]).serve(db_path, stdin=inp, stdout=out)
    assert rc == 0
    assert out.getvalue()


def test_mcp_all_tools(populated_db):
    n = Niyom(populated_db)
    for name, args in [
        ("search_circulars", {"query": "loan", "limit": 5}),
        ("amendment_chain", {"circular_id": "c-brpd-12-2025"}),
        ("rules_as_of", {"date": "2025-06-30", "query": "loan"}),
        ("rules_as_of", {"date": "2025-06-30"}),
        ("whats_new", {"since": "2024-01-01"}),
    ]:
        res = call_tool(n, name, args)
        assert isinstance(res, list)


def test_mcp_handle_initialize(populated_db):
    n = Niyom(populated_db)
    msg = {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}}
    out = handle_message(n, msg)
    assert out is not None


def test_mcp_handle_tools_call_missing(populated_db):
    n = Niyom(populated_db)
    msg = {"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "search_circulars", "arguments": {"query": "loan"}}}
    out = handle_message(n, msg)
    assert out is not None


def test_mcp_handle_notifications(populated_db):
    n = Niyom(populated_db)
    msg = {"jsonrpc": "2.0", "method": "notifications/initialized"}
    assert handle_message(n, msg) is None
    msg2 = {"jsonrpc": "2.0", "method": "ping", "id": 5}
    assert handle_message(n, msg2) is not None
    msg3 = {"jsonrpc": "2.0", "method": "tools/list", "id": 6}
    assert handle_message(n, msg3) is not None
    msg4 = {"jsonrpc": "2.0", "method": "foo", "id": 7}
    out = handle_message(n, msg4)
    assert out is not None and "error" in out
    msg5 = {"jsonrpc": "2.0", "method": "foo"}
    assert handle_message(n, msg5) is None


def test_mcp_handle_tools_call_exception(populated_db):
    n = Niyom(populated_db)
    msg = {"jsonrpc": "2.0", "id": 8, "method": "tools/call",
           "params": {"name": "get_circular", "arguments": {"circular_id": None}}}
    out = handle_message(n, msg)
    assert out is not None


def test_mcp_serve_missing_db(tmp_path):
    import io
    inp = io.StringIO("")
    out = io.StringIO()
    rc = __import__("niyom.mcp.server", fromlist=["serve"]).serve(tmp_path / "nope.db", stdin=inp, stdout=out)
    assert rc == 1
    assert out.getvalue()


def test_mcp_serve_with_bad_json(tmp_path):
    import io

    from niyom.storage.db import Database
    dbp = tmp_path / "t.db"
    db = Database(dbp)
    db.close()
    inp = io.StringIO('not json\n{"jsonrpc":"2.0","id":1,"method":"ping"}\n\n')
    out = io.StringIO()
    rc = __import__("niyom.mcp.server", fromlist=["serve"]).serve(dbp, stdin=inp, stdout=out)
    assert rc == 0
    assert out.getvalue()
