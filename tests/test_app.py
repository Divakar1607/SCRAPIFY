import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app import app
from scraper.discovery import parse_rss_feed, parse_sitemap
from scraper.request_handler import validate_public_url


def test_ssrf_blocks_localhost_and_private_ips():
    for bad_url in [
        "http://localhost:5000",
        "http://127.0.0.1/admin",
        "http://192.168.1.1",
        "http://10.0.0.1",
        "ftp://example.com",
    ]:
        ok, err = validate_public_url(bad_url)
        assert not ok, f"Expected {bad_url} to be blocked"
        assert err


def test_all_pages_render():
    client = app.test_client()
    routes = [
        "/", "/dashboard", "/headlines", "/quotes", "/articles", "/rss",
        "/inspector", "/selector-builder", "/sitemap", "/links", "/images",
        "/batch", "/compare", "/monitor", "/assistant", "/playground",
        "/cleaning", "/analytics", "/templates-manager", "/scheduled",
        "/workspaces", "/notifications", "/audit-logs", "/downloads",
        "/api-docs", "/history", "/saved-collections", "/settings",
    ]
    for route in routes:
        res = client.get(route)
        assert res.status_code == 200, f"Route {route} returned {res.status_code}"


def test_demo_scrape_and_all_exports():
    client = app.test_client()
    res = client.post(
        "/api/scrape",
        json={
            "url": "https://demo.scrapify.local/tech-headlines",
            "extraction_type": "headlines",
            "output_format": "json",
            "max_results": 10,
            "demo_mode": True,
        },
    )
    assert res.status_code == 200
    task_id = res.get_json()["task"]["task_id"]
    for fmt in ["json", "txt", "csv", "xlsx", "pdf"]:
        exp = client.get(f"/export/{task_id}/{fmt}")
        assert exp.status_code == 200, f"Export {fmt} failed"


def test_rss_and_sitemap_parsers():
    rss_xml = """<rss version="2.0"><channel><item><title>AI News</title><link>https://example.com/ai</link></item></channel></rss>"""
    rss_res = parse_rss_feed(rss_xml, "https://example.com/feed")
    assert rss_res["ok"] and rss_res["total"] == 1

    sitemap_xml = """<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"><url><loc>https://example.com/blog/1</loc><lastmod>2026-12-01</lastmod></url></urlset>"""
    sm_res = parse_sitemap(sitemap_xml)
    assert sm_res["ok"] and sm_res["total"] == 1


def test_advanced_tools_and_api_auth():
    client = app.test_client()

    # Unauthorized v1 call
    unauth = client.get("/api/v1/history")
    assert unauth.status_code == 401

    # Authorized v1 call
    auth = client.get("/api/v1/history", headers={"X-API-Key": "scrapify-demo-key"})
    assert auth.status_code == 200

    # Cleaning & Validation
    clean_res = client.post("/api/tools/run", json={"mode": "cleaning", "items": "  <b>Hello</b>  \n  Hello  "})
    assert clean_res.status_code == 200
    assert clean_res.get_json()["quality"]["quality_score"] == 100

    # Assistant
    ai_res = client.post("/api/tools/run", json={"mode": "assistant", "question": "How to fix 403?"})
    assert ai_res.status_code == 200
    assert "403" in ai_res.get_json()["answer"]
