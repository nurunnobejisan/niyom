"""Exports: JSONL (always), Parquet (optional extra), GraphML (pure stdlib).

Each export is written from the SQLite artifact — the DB remains the single
source of truth (PLAN.md → data model).
"""

from __future__ import annotations

import json
from pathlib import Path
from xml.sax.saxutils import escape

from niyom.storage.db import Database


def export_jsonl(db: Database, out_dir: str | Path) -> dict[str, Path]:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    paths: dict[str, Path] = {}

    p = out / "circulars.jsonl"
    with p.open("w", encoding="utf-8") as fh:
        for c in db.all_circulars():
            fh.write(json.dumps(c.to_dict(), ensure_ascii=False) + "\n")
    paths["circulars"] = p

    p = out / "relations.jsonl"
    with p.open("w", encoding="utf-8") as fh:
        for r in db.all_relations():
            fh.write(json.dumps(r.to_dict(), ensure_ascii=False) + "\n")
    paths["relations"] = p

    p = out / "topics.jsonl"
    with p.open("w", encoding="utf-8") as fh:
        for t in db.topic_catalog():
            fh.write(json.dumps(t, ensure_ascii=False) + "\n")
    paths["topics"] = p
    return paths


def export_parquet(db: Database, out_dir: str | Path) -> dict[str, Path]:
    """Requires the [parquet] extra (pyarrow). Raises a clear error otherwise."""
    try:
        import pyarrow as pa
        import pyarrow.parquet as pq
    except ImportError as exc:  # pragma: no cover
        raise RuntimeError(
            "Parquet export requires the optional extra: pip install 'niyom[parquet]'"
        ) from exc

    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    paths: dict[str, Path] = {}

    circ_rows = [c.to_dict() for c in db.all_circulars()]
    if circ_rows:
        for row in circ_rows:
            for k in ("languages", "quality_flags", "topics"):
                row[k] = json.dumps(row.get(k, []), ensure_ascii=False)
        tbl = pa.Table.from_pylist(circ_rows)
        p = out / "circulars.parquet"
        pq.write_table(tbl, p)
        paths["circulars"] = p

    rel_rows = [r.to_dict() for r in db.all_relations()]
    if rel_rows:
        for row in rel_rows:
            row["evidence"] = json.dumps(row.get("evidence", []), ensure_ascii=False)
        tbl = pa.Table.from_pylist(rel_rows)
        p = out / "relations.parquet"
        pq.write_table(tbl, p)
        paths["relations"] = p
    return paths


def export_graphml(db: Database, out_path: str | Path) -> Path:
    """GraphML with circular nodes + typed, attributed edges (stdlib XML)."""
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    lines: list[str] = ['<?xml version="1.0" encoding="UTF-8"?>']
    lines.append('<graphml xmlns="http://graphml.graphdrawing.org/xmlns">')
    keys = [
        ("d_date", "node", "string", "date"),
        ("d_dept", "node", "string", "department"),
        ("d_title", "node", "string", "title"),
        ("d_rel", "edge", "string", "relation"),
        ("d_conf", "edge", "double", "confidence"),
        ("d_method", "edge", "string", "method"),
        ("d_eff", "edge", "string", "effective_date"),
        ("d_ev", "edge", "string", "evidence"),
    ]
    for kid, ktype, kdt, kname in keys:
        lines.append(
            f'  <key id="{kid}" for="{ktype}" attr.name="{kname}" attr.type="{kdt}"/>'
        )
    lines.append('  <graph id="niyom" edgedefault="directed">')
    for c in db.all_circulars():
        lines.append(f'    <node id="{escape(c.id)}">')
        lines.append(f'      <data key="d_date">{escape(c.date)}</data>')
        lines.append(f'      <data key="d_dept">{escape(c.department)}</data>')
        lines.append(f'      <data key="d_title">{escape(c.title)}</data>')
        lines.append("    </node>")
    n = 0
    for r in db.all_relations():
        if not r.target_id:
            continue
        n += 1
        ev = r.evidence[0].quote if r.evidence else ""
        lines.append(
            f'    <edge id="e{n}" source="{escape(r.source_id)}" '
            f'target="{escape(r.target_id)}">'
        )
        lines.append(f'      <data key="d_rel">{r.relation.value}</data>')
        lines.append(f'      <data key="d_conf">{r.confidence}</data>')
        lines.append(f'      <data key="d_method">{r.method.value}</data>')
        lines.append(
            f'      <data key="d_eff">{escape(r.effective_date)}</data>'
        )
        lines.append(f'      <data key="d_ev">{escape(ev[:300])}</data>')
        lines.append("    </edge>")
    lines.append("  </graph>")
    lines.append("</graphml>")
    out.write_text("\n".join(lines), encoding="utf-8")
    return out


def export_all(
    db: Database, out_dir: str | Path, formats: tuple[str, ...] = ("jsonl", "graphml")
) -> dict[str, Path]:
    out = Path(out_dir)
    result: dict[str, Path] = {}
    if "jsonl" in formats:
        result.update(export_jsonl(db, out))
    if "graphml" in formats:
        result["graphml"] = export_graphml(db, out / "niyom.graphml")
    if "parquet" in formats:
        import contextlib

        with contextlib.suppress(RuntimeError):
            result.update(export_parquet(db, out))
    return result
