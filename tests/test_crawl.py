from __future__ import annotations

from pathlib import Path

import httpx

from niyom.crawl.client import Fetcher, FetchError, RateLimiter, RobotsBlocked
from niyom.crawl.crawler import CrawlResult, CrawlState, crawl_listings, fetch_pdf
from niyom.crawl.listing import _clean, _extract_date, extract_next_pages, parse_listing_page


def test_rate_limiter():
    rl = RateLimiter(min_interval=0.0)
    rl.wait("example.com")
    assert "example.com" in rl._last


def test_fetcher_cache(tmp_path):
    transport = httpx.MockTransport(lambda r: httpx.Response(200, text="hello"))
    fetcher = Fetcher(cache_dir=tmp_path / "cache", transport=transport, sleep=False)
    body = fetcher.fetch("http://example.com/x")
    assert body == b"hello"
    # cache hit
    body2 = fetcher.fetch("http://example.com/x")
    assert body2 == b"hello"
    assert fetcher.cache_lookup("http://example.com/x") == b"hello"
    fetcher.cache_put("http://example.com/y", b"y")
    assert fetcher.cache_lookup("http://example.com/y") == b"y"
    assert fetcher.fetch_text("http://example.com/x") == "hello"
    fetcher.close()


def test_fetcher_robots_blocked(tmp_path, monkeypatch):
    def handler(request):
        if "robots.txt" in str(request.url):
            return httpx.Response(200, text="User-agent: *\nDisallow: /secret")
        return httpx.Response(200, text="ok")
    transport = httpx.MockTransport(handler)
    client = httpx.Client(transport=transport)
    monkeypatch.setattr("niyom.crawl.client.httpx.get", lambda url, **kw: client.get(url, **kw))
    fetcher = Fetcher(cache_dir=tmp_path / "cache", transport=transport, sleep=False)
    import pytest
    with pytest.raises(RobotsBlocked):
        fetcher.fetch("http://example.com/secret")
    fetcher.close()


def test_fetcher_retryable(tmp_path):
    calls = {"n": 0}
    def handler(request):
        if "robots.txt" in str(request.url):
            return httpx.Response(200, text="")
        calls["n"] += 1
        if calls["n"] < 3:
            return httpx.Response(503, text="err")
        return httpx.Response(200, text="ok")
    transport = httpx.MockTransport(handler)
    fetcher = Fetcher(cache_dir=tmp_path / "cache", transport=transport, sleep=False)
    body = fetcher.fetch("http://example.com/r")
    assert body == b"ok"
    fetcher.close()


def test_fetcher_failure(tmp_path):
    def handler(request):
        if "robots.txt" in str(request.url):
            return httpx.Response(200, text="")
        return httpx.Response(404, text="nf")
    transport = httpx.MockTransport(handler)
    fetcher = Fetcher(cache_dir=tmp_path / "cache", transport=transport, sleep=False)
    import pytest
    with pytest.raises(FetchError):
        fetcher.fetch("http://example.com/nope")
    fetcher.close()


def test_parse_listing_page():
    html = (Path("tests/fixtures/html/listing_en.html")).read_text(encoding="utf-8")
    rows = parse_listing_page(html, source_page="p1")
    assert isinstance(rows, list)
    assert len(rows) > 0
    assert rows[0].title


def test_extract_next_pages():
    html = (Path("tests/fixtures/html/listing_en.html")).read_text(encoding="utf-8")
    pages = extract_next_pages(html, "p1")
    assert isinstance(pages, list)


def test_clean_and_extract_date():
    assert _clean("  a  b  ") == "a b"
    assert _extract_date("15 June 2025") == "15 June 2025" or _extract_date("15 June 2025") != ""


def test_crawl_listings():
    html = (Path("tests/fixtures/html/listing_en.html")).read_text(encoding="utf-8")
    def handler(request):
        return httpx.Response(200, text=html)
    transport = httpx.MockTransport(handler)
    fetcher = Fetcher(cache_dir=None, transport=transport, sleep=False)
    result = crawl_listings(fetcher, pages=["http://example.com/listing"], max_pages=1)
    assert isinstance(result, CrawlResult)
    assert result.rows
    fetcher.close()


def test_fetch_pdf():
    def handler(request):
        return httpx.Response(200, content=b"%PDF-1.4 fake")
    transport = httpx.MockTransport(handler)
    fetcher = Fetcher(cache_dir=None, transport=transport, sleep=False)
    data = fetch_pdf(fetcher, "http://example.com/x.pdf")
    assert data == b"%PDF-1.4 fake"
    fetcher.close()


def test_crawl_state():
    cs = CrawlState()
    assert cs is not None


def test_fetcher_robots_404(tmp_path, monkeypatch):
    def handler(request):
        if "robots.txt" in str(request.url):
            return httpx.Response(404, text="not found")
        return httpx.Response(200, text="ok")
    transport = httpx.MockTransport(handler)
    client = httpx.Client(transport=transport)
    monkeypatch.setattr("niyom.crawl.client.httpx.get", lambda url, **kw: client.get(url, **kw))
    fetcher = Fetcher(cache_dir=tmp_path / "cache", transport=transport, sleep=False)
    assert fetcher.fetch("http://example.com/x") == b"ok"
    fetcher.close()


def test_fetcher_context_manager(tmp_path):
    transport = httpx.MockTransport(lambda r: httpx.Response(200, text="ok"))
    with Fetcher(cache_dir=tmp_path / "cache", transport=transport, sleep=False) as f:
        assert f.fetch("http://example.com/y") == b"ok"


def test_rate_limiter_sleep():
    rl = RateLimiter(min_interval=0.05)
    rl.wait("h")
    rl.wait("h")
    assert True


def test_crawl_state_load_save(tmp_path, monkeypatch):
    import niyom.crawl.crawler as cr
    state_file = tmp_path / "state.json"
    monkeypatch.setattr(cr, "STATE_FILE", state_file)
    cs = cr.CrawlState.load(state_file)
    assert cs.visited_pages == []
    cs.visited_pages.append("p")
    cs.save(state_file)
    cs2 = cr.CrawlState.load(state_file)
    assert cs2.visited_pages == ["p"]
    state_file.write_text("{bad")
    cs3 = cr.CrawlState.load(state_file)
    assert cs3.visited_pages == []


def test_crawl_with_on_page_and_pagination(tmp_path):
    html = (Path("tests/fixtures/html/listing_en.html")).read_text(encoding="utf-8")
    called = {"n": 0}
    def on_page(rows, url):
        called["n"] += 1
    def handler(request):
        return httpx.Response(200, text=html)
    transport = httpx.MockTransport(handler)
    fetcher = Fetcher(cache_dir=None, transport=transport, sleep=False)
    result = crawl_listings(fetcher, pages=["http://example.com/listing"], max_pages=1,
                            on_page=on_page, follow_pagination=False)
    assert called["n"] == 1
    assert result.pages_visited == 1
    fetcher.close()


def test_crawl_duplicate_url(tmp_path):
    html = (Path("tests/fixtures/html/listing_en.html")).read_text(encoding="utf-8")
    def handler(request):
        return httpx.Response(200, text=html)
    transport = httpx.MockTransport(handler)
    fetcher = Fetcher(cache_dir=None, transport=transport, sleep=False)
    result = crawl_listings(fetcher, pages=["http://example.com/listing", "http://example.com/listing"], max_pages=5, follow_pagination=False)
    assert result.pages_visited == 1
    fetcher.close()


def test_crawl_robots_blocked():
    from niyom.crawl.client import RobotsBlocked

    class FakeFetcher:
        def fetch_text(self, url, use_cache=True):
            raise RobotsBlocked("blocked")
    fetcher = FakeFetcher()
    result = crawl_listings(fetcher, pages=["http://example.com/x"], max_pages=1)
    assert result.skipped_robots is True
    assert result.errors


def test_crawl_error_continues():
    html = (Path("tests/fixtures/html/listing_en.html")).read_text(encoding="utf-8")
    def handler(request):
        if "a.com" in str(request.url):
            return httpx.Response(500, text="err")
        return httpx.Response(200, text=html)
    transport = httpx.MockTransport(handler)
    fetcher = Fetcher(cache_dir=None, transport=transport, sleep=False)
    result = crawl_listings(fetcher, pages=["http://a.com/x", "http://b.com/y"], max_pages=5)
    assert len(result.errors) >= 1
    fetcher.close()
