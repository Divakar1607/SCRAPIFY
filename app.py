import os
import time
import uuid
from datetime import datetime, timezone
from functools import wraps
from typing import Any, Dict, List
from urllib.parse import urlparse

from flask import Flask, jsonify, render_template, request, send_file

from scraper.demo_data import DEMO_HEADLINES_HTML, DEMO_QUOTES_HTML
from scraper.discovery import parse_rss_feed, parse_sitemap
from scraper.export_handler import EXPORTS_DIR, export_records
from scraper.extractors_advanced import (
    analyze_structure,
    check_broken_links,
    extract_article_metadata,
    extract_images,
    extract_links,
)
from scraper.headline_scraper import extract_headlines
from scraper.html_inspector import inspect_html
from scraper.quote_scraper import extract_quotes
from scraper.request_handler import fetch_url
from scraper.text_cleaner import clean_text
from services.ai_service import (
    analyze_sentiment,
    assistant_reply,
    categorize_text,
    recommend_selectors,
    summarize_texts,
)
from services.diff_service import compare_text_lists
from services.storage import (
    add_audit_log,
    add_notification,
    append_item,
    read_dict,
    read_list,
    write_dict,
    write_list,
)
from services.validation_service import clean_dataset, validate_records

app = Flask(__name__)
app.config["JSON_SORT_KEYS"] = False

API_KEY = os.environ.get("SCRAPIFY_API_KEY", "scrapify-demo-key")
_RATE_BUCKETS: Dict[str, List[float]] = {}

TRANSLATIONS = {
    "en": {
        "overview": "Overview & Scrape",
        "headlines": "Headlines",
        "quotes": "Quotes",
        "articles": "Article Metadata",
        "rss": "RSS Feed",
        "inspector": "HTML Inspector",
        "selector_builder": "Selector Builder",
        "sitemap": "Sitemap Explorer",
        "links": "Link Extractor",
        "images": "Image Extractor",
        "batch": "Batch Scraping",
        "compare": "Website Compare",
        "monitor": "Change Monitor",
        "assistant": "AI Assistant",
        "playground": "Playground",
        "cleaning": "Cleaning Studio",
        "analytics": "Analytics",
        "templates": "Templates",
        "scheduled": "Scheduled Tasks",
        "workspaces": "Workspaces",
        "notifications": "Notifications",
        "audit_logs": "Audit Logs",
        "downloads": "Download Center",
        "api_docs": "API Docs",
        "history": "History",
        "saved": "Saved Results",
        "settings": "Settings",
    },
    "ta": {
        "overview": "மேலோட்டம் & சுரண்டல்",
        "headlines": "தலைப்புச் செய்திகள்",
        "quotes": "மேற்கோள்கள்",
        "articles": "கட்டுரை விவரம்",
        "rss": "RSS ஊட்டம்",
        "inspector": "HTML ஆய்வாளர்",
        "selector_builder": "Selector உருவாக்கி",
        "sitemap": "தள வரைபடம்",
        "links": "இணைப்பு பிரிப்பான்",
        "images": "பட பிரிப்பான்",
        "batch": "தொகுப்பு சுரண்டல்",
        "compare": "தள ஒப்பீடு",
        "monitor": "மாற்றக் கண்காணிப்பு",
        "assistant": "AI உதவியாளர்",
        "playground": "சோதனைக் களம்",
        "cleaning": "தரவு சுத்திகரிப்பு",
        "analytics": "பகுப்பாய்வு",
        "templates": "வார்ப்புருக்கள்",
        "scheduled": "திட்டமிட்ட பணிகள்",
        "workspaces": "பணியிடங்கள்",
        "notifications": "அறிவிப்புகள்",
        "audit_logs": "செயல் பதிவுகள்",
        "downloads": "பதிவிறக்க மையம்",
        "api_docs": "API ஆவணம்",
        "history": "வரலாறு",
        "saved": "சேமித்தவை",
        "settings": "அமைப்புகள்",
    },
}


@app.context_processor
def inject_globals():
    prefs = read_dict("preferences.json", {"lang": "en"})
    lang = prefs.get("lang", "en")
    if lang not in TRANSLATIONS:
        lang = "en"
    unread = sum(1 for n in read_list("notifications.json") if not n.get("read"))
    return {"t": TRANSLATIONS[lang], "current_lang": lang, "unread_notifications": unread}


def require_api_key(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        key = request.headers.get("X-API-Key") or request.args.get("api_key")
        if key != API_KEY:
            return jsonify({"ok": False, "error": "Unauthorized: invalid or missing X-API-Key."}), 401
        ip = request.remote_addr or "local"
        now = time.time()
        bucket = [ts for ts in _RATE_BUCKETS.get(ip, []) if now - ts < 60]
        if len(bucket) >= 60:
            return jsonify({"ok": False, "error": "Rate limit exceeded (60 req/min)."}), 429
        bucket.append(now)
        _RATE_BUCKETS[ip] = bucket
        return fn(*args, **kwargs)

    return wrapper


def _compute_stats(history: List[Dict[str, Any]]) -> Dict[str, Any]:
    total_tasks = len(history)
    successful = sum(1 for h in history if h.get("status") == "success")
    failed = total_tasks - successful
    total_headlines = sum(
        h.get("total_records", 0)
        for h in history
        if h.get("extraction_type") in ("headlines", "tech_headlines") and h.get("status") == "success"
    )
    total_quotes = sum(
        h.get("total_records", 0)
        for h in history
        if h.get("extraction_type") == "quotes" and h.get("status") == "success"
    )
    avg_ms = int(sum(h.get("elapsed_ms", 0) for h in history) / max(1, total_tasks))
    success_rate = round((successful / max(1, total_tasks)) * 100, 1) if total_tasks else 0.0
    return {
        "total_tasks": total_tasks,
        "successful_requests": successful,
        "failed_requests": failed,
        "total_headlines": total_headlines,
        "total_quotes": total_quotes,
        "avg_response_ms": avg_ms,
        "success_rate": success_rate,
    }


def _run_scrape_job(
    url: str,
    extraction_type: str = "headlines",
    output_format: str = "json",
    max_results: int = 20,
    css_selector: str | None = None,
    is_demo: bool = False,
) -> Dict[str, Any]:
    task_id = uuid.uuid4().hex[:10]
    created_at = datetime.now(timezone.utc).isoformat()

    if is_demo:
        html_content = DEMO_QUOTES_HTML if extraction_type == "quotes" else DEMO_HEADLINES_HTML
        final_url = "https://demo.scrapify.local/quotes" if extraction_type == "quotes" else "https://demo.scrapify.local/tech-headlines"
        fetch_res = {
            "ok": True,
            "status_code": 200,
            "elapsed_ms": 12,
            "html": html_content,
            "final_url": final_url,
            "error": None,
            "stages": [
                {"stage": "Validating URL", "status": "done", "detail": "Demo Mode bundled HTML"},
                {"stage": "Sending HTTP request", "status": "done", "detail": "Local Demo Source"},
                {"stage": "Receiving webpage", "status": "done", "detail": "HTTP 200 (Demo)"},
            ],
        }
    else:
        fetch_res = fetch_url(url)

    if not fetch_res["ok"]:
        failed_record = {
            "task_id": task_id,
            "url": url,
            "domain": urlparse(url).netloc or url,
            "extraction_type": extraction_type,
            "output_format": output_format,
            "status": "failed",
            "http_status": fetch_res.get("status_code"),
            "elapsed_ms": fetch_res.get("elapsed_ms", 0),
            "total_records": 0,
            "error": fetch_res.get("error"),
            "created_at": created_at,
            "is_demo": is_demo,
            "records": [],
        }
        append_item("scraping_history.json", failed_record)
        add_notification("Scraping Failed", f"{url}: {fetch_res.get('error')}", "error")
        add_audit_log("scrape_failed", f"{url} -> {fetch_res.get('error')}", "failed")
        return {"ok": False, "task_id": task_id, "error": fetch_res["error"], "stages": fetch_res["stages"]}

    stages = list(fetch_res["stages"])
    stages.append({"stage": "Parsing HTML", "status": "done", "detail": "BeautifulSoup lxml parser"})

    final_url = fetch_res["final_url"]
    html_text = fetch_res["html"]

    if extraction_type == "quotes":
        records = extract_quotes(html_text, final_url, max_results=max_results, css_selector=css_selector)
    elif extraction_type == "custom":
        inspected = inspect_html(html_text, final_url, css_selector=css_selector or "h1, h2, p", max_items=max_results)
        records = [
            {
                "tag": m["tag"],
                "text": m["text"],
                "classes": m["classes"],
                "source": urlparse(final_url).netloc or final_url,
                "extracted_at": created_at,
            }
            for m in inspected.get("custom_matches", [])
            if m.get("text")
        ]
    else:
        records = extract_headlines(html_text, final_url, max_results=max_results, css_selector=css_selector)

    for r in records:
        txt = r.get("title") or r.get("quote") or r.get("text") or ""
        r["category"] = categorize_text(txt)["category"]
        r["sentiment"] = analyze_sentiment(txt)["label"]

    stages.append({"stage": "Extracting content", "status": "done", "detail": f"Found {len(records)} items"})
    stages.append({"stage": "Cleaning data", "status": "done", "detail": "Normalized whitespace & removed duplicates"})

    export_path = export_records(task_id, final_url, extraction_type, records, output_format, is_demo=is_demo)
    output_filename = os.path.basename(export_path)
    stages.append({"stage": "Saving results", "status": "done", "detail": f"Saved {output_filename}"})

    task_record = {
        "task_id": task_id,
        "url": final_url,
        "domain": urlparse(final_url).netloc or final_url,
        "extraction_type": extraction_type,
        "output_format": output_format,
        "output_file": output_filename,
        "status": "success",
        "http_status": fetch_res["status_code"],
        "elapsed_ms": fetch_res["elapsed_ms"],
        "total_records": len(records),
        "created_at": created_at,
        "is_demo": is_demo,
        "records": records,
    }
    append_item("scraping_history.json", task_record)
    add_notification("Scraping Completed", f"Extracted {len(records)} {extraction_type} from {task_record['domain']}", "success")
    add_audit_log("scrape_success", f"{final_url} ({len(records)} records)", "success")
    return {"ok": True, "task": task_record, "stages": stages}


# ---------------- PAGE ROUTES ----------------

@app.route("/")
def index():
    return render_template("index.html")


@app.route("/dashboard")
@app.route("/scrape")
def dashboard():
    history = read_list("scraping_history.json")
    stats = _compute_stats(history)
    recent = list(reversed(history[-5:]))
    return render_template("dashboard.html", stats=stats, recent_tasks=recent)


@app.route("/headlines")
def headlines_page():
    history = read_list("scraping_history.json")
    all_headlines: List[Dict[str, Any]] = []
    for task in reversed(history):
        if task.get("extraction_type") in ("headlines", "tech_headlines") and task.get("status") == "success":
            for item in task.get("records", []):
                entry = dict(item)
                entry["task_id"] = task.get("task_id")
                entry["is_demo"] = task.get("is_demo", False)
                all_headlines.append(entry)
    sources = sorted({h.get("source", "") for h in all_headlines if h.get("source")})
    return render_template("headlines.html", headlines=all_headlines, sources=sources)


@app.route("/quotes")
def quotes_page():
    history = read_list("scraping_history.json")
    all_quotes: List[Dict[str, Any]] = []
    categories_set = set()
    for task in reversed(history):
        if task.get("extraction_type") == "quotes" and task.get("status") == "success":
            for item in task.get("records", []):
                entry = dict(item)
                entry["task_id"] = task.get("task_id")
                entry["is_demo"] = task.get("is_demo", False)
                for c in entry.get("categories", []):
                    categories_set.add(c)
                all_quotes.append(entry)
    return render_template("quotes.html", quotes=all_quotes, categories=sorted(categories_set))


@app.route("/inspector")
def inspector_page():
    return render_template("inspector.html")


@app.route("/history")
def history_page():
    history = list(reversed(read_list("scraping_history.json")))
    return render_template("history.html", history=history)


@app.route("/results/<task_id>")
def results_page(task_id: str):
    history = read_list("scraping_history.json")
    task = next((t for t in history if t.get("task_id") == task_id), None)
    if not task:
        return render_template("results.html", task=None), 404
    return render_template("results.html", task=task)


@app.route("/saved-collections")
def saved_collections_page():
    items = list(reversed(read_list("saved_collections.json")))
    return render_template("saved_collections.html", items=items)


@app.route("/settings")
def settings_page():
    return render_template("settings.html")


@app.route("/articles")
def articles_page():
    return render_template("tool_workspace.html", tool_mode="articles", page_heading="Article Metadata Extractor")


@app.route("/rss")
def rss_page():
    return render_template("tool_workspace.html", tool_mode="rss", page_heading="RSS & Atom Feed Scraper")


@app.route("/selector-builder")
def selector_builder_page():
    return render_template("tool_workspace.html", tool_mode="selector_builder", page_heading="Visual CSS Selector Builder")


@app.route("/sitemap")
def sitemap_page():
    return render_template("tool_workspace.html", tool_mode="sitemap", page_heading="Sitemap Explorer & URL Discovery")


@app.route("/links")
def links_page():
    return render_template("tool_workspace.html", tool_mode="links", page_heading="Link Extractor & Broken Link Detector")


@app.route("/images")
def images_page():
    return render_template("tool_workspace.html", tool_mode="images", page_heading="Image URL Extractor")


@app.route("/batch")
def batch_page():
    return render_template("tool_workspace.html", tool_mode="batch", page_heading="Batch URL Processing")


@app.route("/compare")
def compare_page():
    return render_template("tool_workspace.html", tool_mode="compare", page_heading="Website & HTML Comparison")


@app.route("/monitor")
def monitor_page():
    snapshots = list(reversed(read_list("snapshots.json")))
    return render_template("tool_workspace.html", tool_mode="monitor", page_heading="Content Change Monitor", snapshots=snapshots)


@app.route("/assistant")
def assistant_page():
    return render_template("tool_workspace.html", tool_mode="assistant", page_heading="Smart AI Scraping Assistant")


@app.route("/playground")
def playground_page():
    return render_template("inspector.html")


@app.route("/cleaning")
def cleaning_page():
    return render_template("tool_workspace.html", tool_mode="cleaning", page_heading="Data Cleaning & Validation Studio")


@app.route("/analytics")
def analytics_page():
    history = read_list("scraping_history.json")
    stats = _compute_stats(history)
    return render_template("analytics.html", stats=stats)


@app.route("/templates-manager")
def templates_manager_page():
    templates_list = list(reversed(read_list("templates.json")))
    return render_template("management.html", mode="templates", items=templates_list, page_heading="Scraping Templates")


@app.route("/scheduled")
def scheduled_page():
    tasks = list(reversed(read_list("scheduled_tasks.json")))
    return render_template("management.html", mode="scheduled", items=tasks, page_heading="Scheduled Scraping Tasks")


@app.route("/workspaces")
def workspaces_page():
    workspaces = list(reversed(read_list("workspaces.json")))
    return render_template("management.html", mode="workspaces", items=workspaces, page_heading="User Workspaces")


@app.route("/notifications")
def notifications_page():
    items = list(reversed(read_list("notifications.json")))
    return render_template("management.html", mode="notifications", items=items, page_heading="Notification Center")


@app.route("/audit-logs")
def audit_logs_page():
    logs = list(reversed(read_list("audit_logs.json")))
    return render_template("management.html", mode="audit", items=logs, page_heading="Activity Audit Logs")


@app.route("/downloads")
def downloads_page():
    files = []
    if os.path.exists(EXPORTS_DIR):
        for fname in sorted(os.listdir(EXPORTS_DIR), reverse=True):
            fpath = os.path.join(EXPORTS_DIR, fname)
            if os.path.isfile(fpath):
                files.append({"name": fname, "size_kb": round(os.path.getsize(fpath) / 1024, 2)})
    return render_template("management.html", mode="downloads", items=files, page_heading="Download Center")


@app.route("/api-docs")
def api_docs_page():
    return render_template("api_docs.html", api_key=API_KEY)


# ---------------- CORE & ADVANCED API ROUTES ----------------

@app.route("/api/scrape", methods=["POST"])
def api_scrape():
    payload = request.get_json(silent=True) or {}
    url = (payload.get("url") or "").strip()
    extraction_type = (payload.get("extraction_type") or "headlines").strip().lower()
    output_format = (payload.get("output_format") or "json").strip().lower()
    css_selector = (payload.get("css_selector") or "").strip() or None
    is_demo = bool(payload.get("demo_mode", False))
    try:
        max_results = max(1, min(100, int(payload.get("max_results", 20))))
    except (TypeError, ValueError):
        max_results = 20
    if output_format not in ("txt", "json", "csv", "xlsx", "pdf"):
        output_format = "json"

    res = _run_scrape_job(url, extraction_type, output_format, max_results, css_selector, is_demo)
    return (jsonify(res), 200) if res["ok"] else (jsonify(res), 400)


@app.route("/api/inspect", methods=["POST"])
def api_inspect():
    payload = request.get_json(silent=True) or {}
    url = (payload.get("url") or "").strip()
    css_selector = (payload.get("css_selector") or "").strip() or None
    is_demo = bool(payload.get("demo_mode", False))

    if is_demo:
        html_text = DEMO_HEADLINES_HTML
        final_url = "https://demo.scrapify.local/tech-headlines"
        status_code, elapsed_ms = 200, 10
    else:
        res = fetch_url(url)
        if not res["ok"]:
            return jsonify({"ok": False, "error": res["error"]}), 400
        html_text, final_url, status_code, elapsed_ms = res["html"], res["final_url"], res["status_code"], res["elapsed_ms"]

    inspected = inspect_html(html_text, final_url, css_selector=css_selector)
    structure = analyze_structure(html_text)
    suggestions = recommend_selectors(html_text, "headlines")
    return jsonify(
        {
            "ok": True,
            "url": final_url,
            "http_status": status_code,
            "elapsed_ms": elapsed_ms,
            "is_demo": is_demo,
            "inspection": inspected,
            "structure": structure,
            "ai_selectors": suggestions,
        }
    )


@app.route("/api/tools/run", methods=["POST"])
def api_tools_run():
    payload = request.get_json(silent=True) or {}
    mode = (payload.get("mode") or "").strip()
    url = (payload.get("url") or "").strip()
    is_demo = bool(payload.get("demo_mode", False))

    if mode == "assistant":
        return jsonify({"ok": True, **assistant_reply(payload.get("question", ""))})

    if mode == "cleaning":
        raw_items = payload.get("items") or []
        if isinstance(raw_items, str):
            raw_items = [{"text": line} for line in raw_items.splitlines() if line.strip()]
        cleaned = clean_dataset(raw_items)
        quality = validate_records(cleaned)
        return jsonify({"ok": True, "cleaned": cleaned, "quality": quality})

    if mode == "compare":
        old_lines = [l.strip() for l in (payload.get("old_text") or "").splitlines() if l.strip()]
        new_lines = [l.strip() for l in (payload.get("new_text") or "").splitlines() if l.strip()]
        return jsonify({"ok": True, "diff": compare_text_lists(old_lines, new_lines)})

    if mode == "batch":
        urls = [u.strip() for u in (payload.get("urls") or "").splitlines() if u.strip()][:10]
        results = [_run_scrape_job(u, payload.get("extraction_type", "headlines"), "json", 10, None, is_demo) for u in urls]
        return jsonify({"ok": True, "total": len(results), "results": results})

    if is_demo:
        html_text = DEMO_HEADLINES_HTML
        final_url = "https://demo.scrapify.local/tech-headlines"
    else:
        res = fetch_url(url)
        if not res["ok"]:
            return jsonify({"ok": False, "error": res["error"]}), 400
        html_text, final_url = res["html"], res["final_url"]

    if mode == "articles":
        meta = extract_article_metadata(html_text, final_url)
        return jsonify({"ok": True, "metadata": meta})
    if mode == "images":
        return jsonify({"ok": True, "images": extract_images(html_text, final_url)})
    if mode == "links":
        links = extract_links(html_text, final_url)
        checked = check_broken_links(links, max_checks=8) if payload.get("check_broken") else []
        return jsonify({"ok": True, "links": links, "checked": checked})
    if mode == "rss":
        return jsonify(parse_rss_feed(html_text, final_url))
    if mode == "sitemap":
        return jsonify(parse_sitemap(html_text))
    if mode == "selector_builder":
        return jsonify({"ok": True, "suggestions": recommend_selectors(html_text, payload.get("target", "headlines"))})
    if mode == "monitor":
        headlines = [h["title"] for h in extract_headlines(html_text, final_url, max_results=20)]
        snapshots = read_list("snapshots.json")
        prev = next((s for s in reversed(snapshots) if s.get("url") == final_url), None)
        diff = compare_text_lists(prev["items"], headlines) if prev else {"added": headlines, "removed": [], "has_changes": True, "added_count": len(headlines), "removed_count": 0}
        append_item("snapshots.json", {"id": uuid.uuid4().hex[:8], "url": final_url, "items": headlines, "captured_at": datetime.now(timezone.utc).isoformat()})
        return jsonify({"ok": True, "diff": diff, "count": len(headlines)})

    return jsonify({"ok": False, "error": "Unknown tool mode."}), 400


@app.route("/api/language/<lang>", methods=["POST"])
def api_set_language(lang: str):
    if lang not in ("en", "ta"):
        return jsonify({"ok": False, "error": "Unsupported language."}), 400
    prefs = read_dict("preferences.json", {})
    prefs["lang"] = lang
    write_dict("preferences.json", prefs)
    return jsonify({"ok": True, "lang": lang})


@app.route("/api/manage/<kind>", methods=["POST"])
def api_manage_create(kind: str):
    payload = request.get_json(silent=True) or {}
    file_map = {"templates": "templates.json", "scheduled": "scheduled_tasks.json", "workspaces": "workspaces.json"}
    if kind not in file_map:
        return jsonify({"ok": False, "error": "Invalid resource."}), 400
    item = {**payload, "id": uuid.uuid4().hex[:8], "created_at": datetime.now(timezone.utc).isoformat()}
    append_item(file_map[kind], item)
    add_audit_log(f"create_{kind}", str(payload.get("name") or payload.get("url") or item["id"]))
    return jsonify({"ok": True, "item": item})


@app.route("/api/manage/<kind>/<item_id>", methods=["DELETE"])
def api_manage_delete(kind: str, item_id: str):
    file_map = {"templates": "templates.json", "scheduled": "scheduled_tasks.json", "workspaces": "workspaces.json", "notifications": "notifications.json"}
    if kind not in file_map:
        return jsonify({"ok": False, "error": "Invalid resource."}), 400
    items = [i for i in read_list(file_map[kind]) if i.get("id") != item_id]
    write_list(file_map[kind], items)
    return jsonify({"ok": True})


@app.route("/export/<task_id>/<fmt>")
def export_file(task_id: str, fmt: str):
    history = read_list("scraping_history.json")
    task = next((t for t in history if t.get("task_id") == task_id), None)
    if not task:
        return jsonify({"ok": False, "error": "Task not found."}), 404
    try:
        path = export_records(
            task_id=task_id,
            source_url=task.get("url", ""),
            extraction_type=task.get("extraction_type", "headlines"),
            records=task.get("records", []),
            fmt=fmt,
            is_demo=bool(task.get("is_demo", False)),
        )
        add_audit_log("export", f"Exported {task_id} as {fmt}")
        return send_file(path, as_attachment=True, download_name=os.path.basename(path))
    except ValueError as exc:
        return jsonify({"ok": False, "error": str(exc)}), 400


@app.route("/downloads/file/<filename>")
def download_existing_file(filename: str):
    from werkzeug.utils import secure_filename

    safe_name = secure_filename(filename)
    path = os.path.abspath(os.path.join(EXPORTS_DIR, safe_name))
    if not path.startswith(EXPORTS_DIR) or not os.path.exists(path):
        return jsonify({"ok": False, "error": "File not found."}), 404
    return send_file(path, as_attachment=True, download_name=safe_name)


@app.route("/api/save-item", methods=["POST"])
def api_save_item():
    payload = request.get_json(silent=True) or {}
    title = clean_text(payload.get("title") or payload.get("quote") or "")
    if not title:
        return jsonify({"ok": False, "error": "Item content is required."}), 400
    new_item = append_item(
        "saved_collections.json",
        {
            "id": uuid.uuid4().hex[:10],
            "type": clean_text(payload.get("type") or "headline"),
            "content": title,
            "author": clean_text(payload.get("author") or ""),
            "source": clean_text(payload.get("source") or ""),
            "url": (payload.get("url") or "").strip(),
            "saved_at": datetime.now(timezone.utc).isoformat(),
        },
    )
    return jsonify({"ok": True, "item": new_item})


@app.route("/api/delete-item/<item_id>", methods=["DELETE"])
def api_delete_item(item_id: str):
    filtered = [i for i in read_list("saved_collections.json") if i.get("id") != item_id]
    write_list("saved_collections.json", filtered)
    return jsonify({"ok": True})


@app.route("/api/history/<task_id>", methods=["DELETE"])
def api_delete_history(task_id: str):
    filtered = [h for h in read_list("scraping_history.json") if h.get("task_id") != task_id]
    write_list("scraping_history.json", filtered)
    return jsonify({"ok": True})


@app.route("/api/statistics")
def api_statistics():
    history = read_list("scraping_history.json")
    stats = _compute_stats(history)
    by_domain: Dict[str, int] = {}
    by_day: Dict[str, int] = {}
    sentiments = {"positive": 0, "neutral": 0, "negative": 0}
    categories: Dict[str, int] = {}
    for h in history:
        domain = h.get("domain") or "unknown"
        by_domain[domain] = by_domain.get(domain, 0) + 1
        day = (h.get("created_at") or "")[:10]
        if day:
            by_day[day] = by_day.get(day, 0) + 1
        for r in h.get("records", []):
            s = r.get("sentiment", "neutral")
            sentiments[s] = sentiments.get(s, 0) + 1
            c = r.get("category", "General")
            categories[c] = categories.get(c, 0) + 1

    return jsonify({"summary": stats, "by_domain": by_domain, "by_day": by_day, "sentiments": sentiments, "categories": categories})


# ---------------- DOCUMENTED REST API v1 ----------------

@app.route("/api/v1/scrape", methods=["POST"])
@require_api_key
def api_v1_scrape():
    payload = request.get_json(silent=True) or {}
    res = _run_scrape_job(
        url=(payload.get("url") or "").strip(),
        extraction_type=(payload.get("extraction_type") or "headlines").strip().lower(),
        output_format=(payload.get("output_format") or "json").strip().lower(),
        max_results=int(payload.get("max_results", 20)),
        css_selector=payload.get("css_selector"),
        is_demo=bool(payload.get("demo_mode", False)),
    )
    return (jsonify(res), 200) if res["ok"] else (jsonify(res), 400)


@app.route("/api/v1/history", methods=["GET"])
@require_api_key
def api_v1_history():
    return jsonify({"ok": True, "history": read_list("scraping_history.json")})


if __name__ == "__main__":
    app.run(debug=True, host="127.0.0.1", port=5000)
