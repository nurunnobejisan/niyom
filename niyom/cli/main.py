"""Niyom CLI (`niyom`).

    niyom update                        crawl + extract + relations (incremental)
    niyom search "loan rescheduling" [--as-of 2025-06-30]
    niyom show <id>                     full record + relations
    niyom chain <id>                    amendment chain
    niyom as-of 2025-06-30 [--topic fx]
    niyom whats-new --since 2026-11-01
    niyom review                        work the human relation-review queue
    niyom export --format jsonl,graphml [--out data/exports]
    niyom stats
    niyom ingest --dir <fixtures>       build a DB from local fixture files
    niyom site --out site/output        generate the static site
    niyom digest --week 2026-W48        generate the weekly digest
"""

from __future__ import annotations

import json
from pathlib import Path

import typer
from rich.console import Console
from rich.table import Table

from niyom.config import DB_PATH, DISCLAIMER, REVIEW_QUEUE
from niyom.core import Niyom

app = typer.Typer(
    name="niyom",
    help=f"Niyom — Bangladesh Bank circulars as a knowledge graph. {DISCLAIMER}",
    add_completion=False,
    no_args_is_help=True,
)
review_app = typer.Typer(help="Human review queue for extracted relations.")
app.add_typer(review_app, name="review")

console = Console()
err = Console(stderr=True)


def _load_db(path: Path | None, readonly: bool = True) -> Niyom:
    from niyom.storage.db import Database

    db_path = path or DB_PATH
    if readonly and str(db_path) != ":memory:" and not Path(db_path).exists():
        err.print(f"[red]No database at {db_path} — run `niyom update` first.[/red]")
        raise typer.Exit(1)
    return Niyom(Database(db_path, readonly=readonly))


def _print_hits(hits) -> None:
    if not hits:
        console.print("[yellow]No results.[/yellow]")
        return
    table = Table(show_header=True, header_style="bold")
    table.add_column("id")
    table.add_column("date")
    table.add_column("dept")
    table.add_column("title")
    for h in hits:
        table.add_row(h.id, h.date, h.department, (h.title or "")[:70])
    console.print(table)
    console.print(f"[dim]{len(hits)} result(s) · {DISCLAIMER}[/dim]")


@app.command()
def update(
    db: Path | None = typer.Option(None, "--db", help="path to niyom.db"),
    pages: int = typer.Option(5, "--pages", help="max listing pages to walk"),
    pdfs: int = typer.Option(50, "--pdfs", help="max PDFs to fetch this run"),
    llm: bool = typer.Option(False, "--llm", help="enable the LLM relation stage"),
    ingest: Path | None = typer.Option(
        None, "--ingest", help="skip crawl; read listing JSON/HTML from this dir"
    ),
) -> None:
    """Incremental crawl → extract → relations → index."""
    from niyom.pipeline import run_pipeline

    fetcher = None
    rows = None
    if ingest is not None:
        rows = _rows_from_dir(ingest)
    else:
        from niyom.crawl.client import Fetcher

        fetcher = Fetcher()
    llm_client = None
    if llm:
        llm_client = _make_llm()
    db_obj, report = run_pipeline(
        fetcher=fetcher,
        max_pages=pages,
        max_pdfs=pdfs,
        use_llm=llm,
        llm=llm_client,
        ingest=rows,
        db_path=db or DB_PATH,
    )
    db_obj.close()
    console.print("[bold green]update complete[/bold green]")
    for k, v in report.to_dict().items():
        if k != "errors":
            console.print(f"  {k}: {v}")
    for e in report.errors[:10]:
        console.print(f"  [red]error:[/red] {e}")


@app.command()
def search(
    query: str,
    as_of: str = typer.Option("", "--as-of", help="YYYY-MM-DD time filter"),
    limit: int = typer.Option(10, "--limit"),
    topic: str = typer.Option("", "--topic"),
    department: str = typer.Option("", "--department"),
    db: Path | None = typer.Option(None, "--db"),
    json_out: bool = typer.Option(False, "--json", help="machine-readable output"),
) -> None:
    """Full-text (BM25) search with optional time filter."""
    with _load_db(db) as n:
        hits = n.search(query, as_of=as_of, limit=limit,
                        topic=topic, department=department)
        if json_out:
            console.print_json(json.dumps([h.to_dict() for h in hits],
                                          ensure_ascii=False))
        else:
            _print_hits(hits)


@app.command()
def show(
    circular_id: str,
    db: Path | None = typer.Option(None, "--db"),
    json_out: bool = typer.Option(False, "--json"),
) -> None:
    """Show one circular with metadata, topics and relations."""
    with _load_db(db) as n:
        c = n.get(circular_id)
        if c is None:
            err.print(f"[red]unknown circular: {circular_id}[/red]")
            raise typer.Exit(1)
        rels = n.relations(c.id)
        payload = {
            "circular": c.to_dict(),
            "topics": n.db.topics_for(c.id),
            "outgoing": [r.to_dict() for r in rels["outgoing"]],
            "incoming": [r.to_dict() for r in rels["incoming"]],
            "disclaimer": DISCLAIMER,
        }
        if json_out:
            console.print_json(json.dumps(payload, ensure_ascii=False))
            return
        console.print(f"[bold]{c.id}[/bold]  {c.date}  [{c.department}]")
        console.print(c.title)
        console.print(f"[dim]source: {c.source_url or c.pdf_url}[/dim]")
        console.print(f"topics: {', '.join(n.db.topics_for(c.id)) or '—'}")
        if rels["outgoing"]:
            console.print("[bold]outgoing relations[/bold]")
            for r in rels["outgoing"]:
                ev = r.evidence[0].quote[:100] if r.evidence else ""
                console.print(
                    f"  → {r.relation.value} {r.target_id or r.target_ref} "
                    f"({r.method.value}, {r.confidence})  “{ev}”"
                )
        if rels["incoming"]:
            console.print("[bold]incoming relations[/bold]")
            for r in rels["incoming"]:
                ev = r.evidence[0].quote[:100] if r.evidence else ""
                console.print(
                    f"  ← {r.relation.value} from {r.source_id} "
                    f"({r.method.value}, {r.confidence})  “{ev}”"
                )
        console.print(f"[dim]{DISCLAIMER}[/dim]")


@app.command()
def chain(
    circular_id: str,
    db: Path | None = typer.Option(None, "--db"),
    json_out: bool = typer.Option(False, "--json"),
) -> None:
    """Print the amendment chain around a circular."""
    with _load_db(db) as n:
        ids = n.chain(circular_id)
        if not ids:
            err.print(f"[red]unknown circular: {circular_id}[/red]")
            raise typer.Exit(1)
        if json_out:
            console.print_json(json.dumps({"chain": ids}))
            return
        console.print("[bold]amendment chain[/bold] (causal order)")
        for i, item_id in enumerate(ids):
            c = n.get(item_id)
            marker = "└─" if item_id == circular_id else ("├─" if i else "  ")
            title = (c.title[:60] if c else "?")
            console.print(f"  {marker} {item_id}  {c.date if c else ''}  {title}")
        console.print(f"[dim]{DISCLAIMER}[/dim]")


@app.command("as-of")
def as_of_cmd(
    date: str = typer.Argument(..., help="YYYY-MM-DD"),
    topic: str = typer.Option("", "--topic"),
    department: str = typer.Option("", "--department"),
    limit: int = typer.Option(30, "--limit"),
    db: Path | None = typer.Option(None, "--db"),
    json_out: bool = typer.Option(False, "--json"),
) -> None:
    """What the rules were on a given date."""
    with _load_db(db) as n:
        rows = n.as_of(date, topic=topic, department=department)[:limit]
        if json_out:
            console.print_json(json.dumps([
                {"id": c.id, "title": c.title, "date": c.date,
                 "source_url": c.source_url} for c in rows
            ], ensure_ascii=False))
            return
        table = Table(show_header=True, header_style="bold")
        table.add_column("id")
        table.add_column("date")
        table.add_column("title")
        for c in rows:
            table.add_row(c.id, c.date, (c.title or "")[:70])
        console.print(table)
        console.print(f"[dim]{len(rows)} circular(s) in force on {date} · {DISCLAIMER}[/dim]")


@app.command("whats-new")
def whats_new(
    since: str = typer.Option("", "--since", help="YYYY-MM-DD (default: 30 days)"),
    limit: int = typer.Option(30, "--limit"),
    db: Path | None = typer.Option(None, "--db"),
    json_out: bool = typer.Option(False, "--json"),
) -> None:
    """Circulars issued since a date."""
    if not since:
        from datetime import date, timedelta

        since = (date.today() - timedelta(days=30)).isoformat()
    with _load_db(db) as n:
        rows = n.whats_new(since, limit=limit)
        if json_out:
            console.print_json(json.dumps([
                {"id": c.id, "title": c.title, "date": c.date,
                 "department": c.department, "source_url": c.source_url}
                for c in rows
            ], ensure_ascii=False))
            return
        if not rows:
            console.print(f"[yellow]Nothing new since {since}.[/yellow]")
            return
        for c in rows:
            console.print(f"  {c.date}  [{c.department}]  {c.title}")
            console.print(f"    [dim]{c.source_url or c.pdf_url}[/dim]")
        console.print(f"[dim]{len(rows)} new · {DISCLAIMER}[/dim]")


@app.command()
def export(
    fmt: str = typer.Option("jsonl,graphml", "--format",
                            help="comma list: jsonl,parquet,graphml"),
    out: Path = typer.Option(Path("data/exports"), "--out"),
    db: Path | None = typer.Option(None, "--db"),
) -> None:
    """Export the graph to JSONL / Parquet / GraphML."""
    with _load_db(db) as n:
        formats = tuple(f.strip() for f in fmt.split(",") if f.strip())
        paths = n.export(out, formats=formats)
        for name, p in paths.items():
            console.print(f"  {name}: {p}")


@app.command()
def stats(db: Path | None = typer.Option(None, "--db")) -> None:
    """Dataset statistics."""
    with _load_db(db) as n:
        console.print_json(json.dumps(n.stats(), ensure_ascii=False, indent=2))


@app.command()
def digest(
    topics: str = typer.Option("", "--topics", help="comma-separated topic filter"),
    since: str = typer.Option("", "--since", help="YYYY-MM-DD (default: 30 days)"),
    send: bool = typer.Option(False, "--send", help="actually send (default: dry run)"),
    dry_run: bool = typer.Option(True, "--dry-run/--no-dry-run", help="print only"),
    db: Path | None = typer.Option(None, "--db"),
) -> None:
    """Build (and optionally send) a topic-filtered digest."""
    from datetime import date, timedelta

    if not since:
        since = (date.today() - timedelta(days=30)).isoformat()
    with _load_db(db) as n:
        rows = n.whats_new(since, limit=1000)
        topic_list = [t.strip() for t in topics.split(",") if t.strip()]
        from niyom.digest import run_digest

        result = run_digest(rows, topics=topic_list or None, dry_run=dry_run and not send,
                            send=send)
        console.print(f"[dim]digest: {result['count']} circular(s) · "
                      f"delivered={result['delivered']}[/dim]")


# --- review subcommands -----------------------------------------------------

@review_app.callback(invoke_without_command=True)
def review_root(
    ctx: typer.Context,
    db: Path | None = typer.Option(None, "--db"),
    queue: Path = typer.Option(REVIEW_QUEUE, "--queue"),
) -> None:
    """Show open items in the relation-review queue."""
    if ctx.invoked_subcommand:
        return
    from niyom.relations.pipeline import read_queue

    rows = [r for r in read_queue(queue) if not (r.get("verdict") or "").strip()]
    if not rows:
        console.print("[green]review queue is empty[/green]")
        return
    table = Table(show_header=True, header_style="bold")
    table.add_column("#")
    table.add_column("source")
    table.add_column("relation")
    table.add_column("target")
    table.add_column("conf")
    table.add_column("evidence")
    for i, r in enumerate(rows, 1):
        table.add_row(str(i), r["source_id"], r["relation"],
                      r["target_ref"][:30], r["confidence"],
                      (r["evidence_quote"] or "")[:50])
    console.print(table)
    console.print(
        "[dim]Accept/reject: `niyom review accept <n>` / `niyom review reject <n>` "
        "or edit verdicts directly in the CSV.[/dim]"
    )


@review_app.command("accept")
def review_accept(
    index: int = typer.Argument(..., help="1-based row number shown above"),
    queue: Path = typer.Option(REVIEW_QUEUE, "--queue"),
    db: Path | None = typer.Option(None, "--db"),
    reviewer: str = typer.Option("cli", "--reviewer"),
) -> None:
    """Accept a queued relation (writes it to the DB as method=human)."""
    _set_verdict(index, "accept", queue, db, reviewer)


@review_app.command("reject")
def review_reject(
    index: int = typer.Argument(...),
    queue: Path = typer.Option(REVIEW_QUEUE, "--queue"),
    db: Path | None = typer.Option(None, "--db"),
    reviewer: str = typer.Option("cli", "--reviewer"),
) -> None:
    """Reject a queued relation."""
    _set_verdict(index, "reject", queue, db, reviewer)


def _set_verdict(index: int, verdict: str, queue: Path, db, reviewer: str) -> None:
    import csv

    from niyom.relations.pipeline import apply_verdicts, read_queue

    rows = read_queue(queue)
    open_rows = [r for r in rows if not (r.get("verdict") or "").strip()]
    if not (1 <= index <= len(open_rows)):
        err.print(f"[red]row {index} not found (queue has {len(open_rows)} open)[/red]")
        raise typer.Exit(1)
    target = open_rows[index - 1]
    target["verdict"] = verdict
    target["reviewer"] = reviewer
    # rewrite the whole file with updated verdicts
    if queue.exists():
        fieldnames = list(rows[0].keys())
        with queue.open("w", newline="", encoding="utf-8") as fh:
            writer = csv.DictWriter(fh, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(rows)
    if verdict == "accept" and db is not None:
        accepted, _ = apply_verdicts([target])
        if accepted:
            from niyom.storage.db import Database

            with Database(db, readonly=False) as database:
                for rel in accepted:
                    database.insert_relation(rel)
    console.print(f"[green]{verdict}ed row {index}[/green]")


# --- helpers ----------------------------------------------------------------

def _rows_from_dir(path: Path) -> list:
    """Load listing rows from a directory of JSON files (fixture/demo ingest)."""
    from niyom.models import ListingRow

    rows: list[ListingRow] = []
    for f in sorted(path.glob("*.json")):
        data = json.loads(f.read_text(encoding="utf-8"))
        for item in data if isinstance(data, list) else [data]:
            rows.append(ListingRow(**item))
    return rows


def _make_llm():
    import os

    from niyom.relations.llm import HttpLLM, MockLLM

    key = os.environ.get("NIYOM_LLM_API_KEY", "")
    endpoint = os.environ.get("NIYOM_LLM_ENDPOINT", "")
    if key and endpoint:
        return HttpLLM(endpoint=endpoint, api_key=key,
                       model=os.environ.get("NIYOM_LLM_MODEL", ""))
    err.print("[yellow]No NIYOM_LLM_API_KEY set — using MockLLM (offline).[/yellow]")
    return MockLLM()


if __name__ == "__main__":
    app()
