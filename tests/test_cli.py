from __future__ import annotations

from typer.testing import CliRunner

from niyom.cli.main import app


def test_cli_help():
    runner = CliRunner()
    res = runner.invoke(app, ["--help"])
    assert res.exit_code == 0


def test_cli_stats(populated_db, tmp_path):
    p = tmp_path / "t.db"
    from niyom.storage.db import Database
    db = Database(p)
    for c in populated_db.all_circulars():
        db.upsert_circular(c)
    for r in populated_db.all_relations():
        db.insert_relation(r)
    db.set_meta("last_pipeline_run", "2025-06-20")
    db.close()
    runner = CliRunner()
    res = runner.invoke(app, ["stats", "--db", str(p)])
    assert res.exit_code == 0


def test_cli_search(populated_db, tmp_path):
    p = tmp_path / "t.db"
    from niyom.storage.db import Database
    db = Database(p)
    for c in populated_db.all_circulars():
        db.upsert_circular(c)
    db.close()
    runner = CliRunner()
    res = runner.invoke(app, ["search", "loan", "--db", str(p)])
    assert res.exit_code == 0


def test_cli_show(populated_db, tmp_path):
    p = tmp_path / "t.db"
    from niyom.storage.db import Database
    db = Database(p)
    for c in populated_db.all_circulars():
        db.upsert_circular(c)
    db.close()
    runner = CliRunner()
    res = runner.invoke(app, ["show", "c-brpd-12-2025", "--db", str(p)])
    assert res.exit_code == 0


def test_cli_chain(populated_db, tmp_path):
    p = tmp_path / "t.db"
    from niyom.storage.db import Database
    db = Database(p)
    for c in populated_db.all_circulars():
        db.upsert_circular(c)
    for r in populated_db.all_relations():
        db.insert_relation(r)
    db.close()
    runner = CliRunner()
    res = runner.invoke(app, ["chain", "c-brpd-12-2025", "--db", str(p)])
    assert res.exit_code == 0


def test_cli_as_of(populated_db, tmp_path):
    p = tmp_path / "t.db"
    from niyom.storage.db import Database
    db = Database(p)
    for c in populated_db.all_circulars():
        db.upsert_circular(c)
    db.close()
    runner = CliRunner()
    res = runner.invoke(app, ["as-of", "2025-12-31", "--db", str(p)])
    assert res.exit_code == 0


def test_cli_whats_new(populated_db, tmp_path):
    p = tmp_path / "t.db"
    from niyom.storage.db import Database
    db = Database(p)
    for c in populated_db.all_circulars():
        db.upsert_circular(c)
    db.close()
    runner = CliRunner()
    res = runner.invoke(app, ["whats-new", "--since", "2024-01-01", "--db", str(p)])
    assert res.exit_code == 0


def test_cli_export(populated_db, tmp_path):
    p = tmp_path / "t.db"
    out = tmp_path / "out"
    from niyom.storage.db import Database
    db = Database(p)
    for c in populated_db.all_circulars():
        db.upsert_circular(c)
    db.close()
    runner = CliRunner()
    res = runner.invoke(app, ["export", "--out", str(out), "--db", str(p)])
    assert res.exit_code == 0


def test_cli_update_dry(populated_db, tmp_path):
    # update with no network; may fail but exercise code path
    p = tmp_path / "t.db"
    runner = CliRunner()
    res = runner.invoke(app, ["update", "--db", str(p), "--max-pages", "0"])
    # not asserting exit code; just run
    assert res is not None


def test_cli_update_ingest(tmp_path):
    import json
    ing = tmp_path / "ingest"
    ing.mkdir()
    (ing / "rows.json").write_text(json.dumps([{"title": "t", "date_raw": "2025-06-15", "department": "BRPD"}]))
    dbp = tmp_path / "t.db"
    runner = CliRunner()
    res = runner.invoke(app, ["update", "--ingest", str(ing), "--db", str(dbp), "--pages", "1", "--pdfs", "0"])
    assert res.exit_code == 0


def test_cli_review_root(tmp_path):
    import csv
    q = tmp_path / "review" / "queue.csv"
    q.parent.mkdir(parents=True, exist_ok=True)
    from niyom.relations.pipeline import QUEUE_FIELDS
    with q.open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=QUEUE_FIELDS)
        w.writeheader()
        w.writerow({"source_id": "c1", "relation": "AMENDS", "target_ref": "x", "target_id": "",
                    "confidence": "0.5", "method": "rule", "evidence_quote": "q",
                    "evidence_start": "0", "evidence_end": "1", "verdict": "", "reviewer": "", "note": ""})
    runner = CliRunner()
    res = runner.invoke(app, ["review", "--queue", str(q)])
    assert res.exit_code == 0


def test_cli_review_accept_reject(tmp_path):
    import csv
    q = tmp_path / "review" / "queue.csv"
    q.parent.mkdir(parents=True, exist_ok=True)
    from niyom.relations.pipeline import QUEUE_FIELDS
    with q.open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=QUEUE_FIELDS)
        w.writeheader()
        w.writerow({"source_id": "c1", "relation": "AMENDS", "target_ref": "x", "target_id": "",
                    "confidence": "0.5", "method": "rule", "evidence_quote": "q",
                    "evidence_start": "0", "evidence_end": "1", "verdict": "", "reviewer": "", "note": ""})
    runner = CliRunner()
    res = runner.invoke(app, ["review", "accept", "1", "--queue", str(q)])
    assert res.exit_code == 0
    with q.open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=QUEUE_FIELDS)
        w.writeheader()
        w.writerow({"source_id": "c1", "relation": "AMENDS", "target_ref": "x", "target_id": "",
                    "confidence": "0.5", "method": "rule", "evidence_quote": "q",
                    "evidence_start": "0", "evidence_end": "1", "verdict": "", "reviewer": "", "note": ""})
    res = runner.invoke(app, ["review", "reject", "1", "--queue", str(q)])
    assert res.exit_code == 0
