"""Scraper CLI command for niyom, adapted from job-automation's scripts/scrape.mjs."""

from __future__ import annotations

import argparse

import typer
from rich.console import Console

from niyom.scripts.scrape import main as scrape_main

console = Console()

scrape_app = typer.Typer(help="Run the BB circular scraper (incremental crawl).")


@scrape_app.command()
def run(
    pages: int = typer.Option(5, "--pages", help="max listing pages to parse (default: 5)"),
    pdfs: int = typer.Option(10, "--pdfs", help="max PDFs to download (default: 10)"),
    bb_only: bool = typer.Option(
        False, "--bb-only", help="BB portal only (run from PC with Bangladeshi IP/proxy)"
    ),
    proxy: str = typer.Option("", "--proxy", help="BB proxy URL (http://user:pass@host:port)"),
    dry_run: bool = typer.Option(
        False, "--dry-run", help="Print matches without updating state or downloading PDFs"
    ),
    verbose: bool = typer.Option(False, "--verbose", help="Verbose logging"),
) -> None:
    """Run the BB circular scraper (equivalent to `npm run check` from job-automation)."""
    import logging

    if verbose:
        logging.basicConfig(level=logging.INFO)

    # Build args for the scrape module
    args = argparse.Namespace(
        pages=pages,
        pdfs=pdfs,
        bb_only=bb_only,
        proxy=proxy,
        dry_run=dry_run,
    )

    # Run the scraper
    scrape_main(args)


app = typer.Typer()
app.add_typer(scrape_app, name="scrape", help="Run the BB circular scraper")
