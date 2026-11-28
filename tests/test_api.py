from __future__ import annotations

from fastapi.testclient import TestClient

from niyom.api.app import create_app


def test_api_health(populated_db, tmp_path):
    # create a db file
    p = tmp_path / "t.db"
    # reuse populated_db by saving to file via new db
    from niyom.storage.db import Database
    db = Database(p)
    for c in populated_db.all_circulars():
        db.upsert_circular(c)
    # copy relations
    for r in populated_db.all_relations():
        db.insert_relation(r)
    db.set_meta("last_pipeline_run", "2025-06-20")
    db.close()
    app = create_app(p)
    client = TestClient(app)
    r = client.get("/health")
    assert r.status_code == 200
    r = client.get("/stats")
    assert r.status_code == 200
    r = client.get("/search", params={"q": "loan"})
    assert r.status_code == 200
    r = client.get("/circulars/c-brpd-12-2025")
    assert r.status_code == 200
    r = client.get("/circulars/c-brpd-12-2025/relations")
    assert r.status_code == 200
    r = client.get("/circulars/c-brpd-12-2025/status", params={"date": "2025-06-30"})
    assert r.status_code == 200
    r = client.get("/circulars/c-brpd-12-2025/chain")
    assert r.status_code == 200
    r = client.get("/as-of/2025-12-31")
    assert r.status_code == 200
    r = client.get("/whats-new", params={"since": "2024-01-01"})
    assert r.status_code == 200
    r = client.get("/topics")
    assert r.status_code == 200
    # missing circular
    r = client.get("/circulars/nope")
    assert r.status_code == 404
    # topic by slug (may 404 if no catalog)
    client.get("/topics/loan")
