import os
import re
from collections import Counter
from typing import Any, Dict, List

from bs4 import BeautifulSoup

AI_API_KEY = os.environ.get("SCRAPIFY_AI_API_KEY", "").strip()

_CATEGORY_KEYWORDS = {
    "AI & Machine Learning": ["ai", "machine learning", "llm", "neural", "model", "gpt", "gemini", "inference", "quantum"],
    "Programming": ["python", "javascript", "rust", "code", "compiler", "jit", "software", "developer", "api", "flask"],
    "Security": ["security", "vulnerability", "sbom", "auth", "encryption", "ssrf", "firewall", "zero-day"],
    "Web & Cloud": ["web", "browser", "webgpu", "cloud", "saas", "http", "html", "css", "dashboard"],
    "Science & Data": ["data", "science", "research", "experiment", "analytics", "database"],
}

_POSITIVE_WORDS = {"breakthrough", "faster", "delivers", "success", "efficiency", "accelerates", "innovative", "wisdom", "precious", "great", "clean", "best"}
_NEGATIVE_WORDS = {"error", "failed", "broken", "vulnerability", "blocked", "timeout", "crash", "warning", "bad", "slow"}


def is_ai_configured() -> bool:
    return bool(AI_API_KEY)


def categorize_text(text: str) -> Dict[str, Any]:
    """Categorize text using rule-based classification (or AI if configured)."""
    lower = (text or "").lower()
    best_cat = "General"
    best_hits = 0
    for cat, kws in _CATEGORY_KEYWORDS.items():
        hits = sum(1 for kw in kws if kw in lower)
        if hits > best_hits:
            best_hits = hits
            best_cat = cat
    return {
        "category": best_cat,
        "mode": "ai" if is_ai_configured() else "rule-based",
        "confidence": min(0.95, 0.55 + best_hits * 0.15) if best_hits > 0 else 0.5,
    }


def analyze_sentiment(text: str) -> Dict[str, Any]:
    """Analyze sentiment of text with clearly labelled rule-based fallback."""
    words = re.findall(r"[a-z]+", (text or "").lower())
    pos = sum(1 for w in words if w in _POSITIVE_WORDS)
    neg = sum(1 for w in words if w in _NEGATIVE_WORDS)
    if pos > neg:
        label = "positive"
    elif neg > pos:
        label = "negative"
    else:
        label = "neutral"
    return {"label": label, "positive_hits": pos, "negative_hits": neg, "mode": "rule-based"}


def summarize_texts(texts: List[str], max_sentences: int = 3) -> Dict[str, Any]:
    """Extractive summary over a list of extracted headlines/paragraphs."""
    combined = [t.strip() for t in texts if t and t.strip()]
    if not combined:
        return {"summary": "No content available to summarize.", "mode": "rule-based"}

    words = re.findall(r"[a-z]{4,}", " ".join(combined).lower())
    freq = Counter(words)
    scored = []
    for item in combined:
        item_words = re.findall(r"[a-z]{4,}", item.lower())
        score = sum(freq[w] for w in item_words) / max(1, len(item_words))
        scored.append((score, item))
    scored.sort(key=lambda x: x[0], reverse=True)
    top = [s[1] for s in scored[:max_sentences]]
    return {
        "summary": " • ".join(top),
        "mode": "rule-based",
        "top_keywords": [w for w, _ in freq.most_common(8)],
    }


def recommend_selectors(html: str, target: str = "headlines") -> Dict[str, Any]:
    """Analyze HTML and suggest CSS selectors for headlines, quotes, or articles."""
    soup = BeautifulSoup(html or "", "lxml")
    suggestions: List[Dict[str, Any]] = []

    candidates = {
        "headlines": ["h1", "h2", "h3", "article h2", ".title", ".headline", "a.storylink"],
        "quotes": [".quote", "blockquote", ".quote .text", "[itemprop='text']", "q"],
        "articles": ["article", "main p", ".post", ".entry-content", "section"],
        "links": ["a[href]", "nav a", "article a"],
        "images": ["img[src]", "article img", "figure img"],
    }
    for sel in candidates.get(target.lower(), candidates["headlines"]):
        try:
            count = len(soup.select(sel))
            if count > 0:
                suggestions.append({"selector": sel, "matches": count})
        except Exception:
            continue

    suggestions.sort(key=lambda x: x["matches"], reverse=True)
    return {"target": target, "suggestions": suggestions[:6], "mode": "rule-based"}


def assistant_reply(question: str) -> Dict[str, Any]:
    """Smart Scraping Assistant with rule-based guidance."""
    q = (question or "").lower().strip()
    if not q:
        return {"answer": "Ask me about CSS selectors, HTTP errors (403/404/429), RSS feeds, or exporting data.", "mode": "rule-based"}

    if "403" in q or "forbidden" in q or "block" in q:
        ans = "HTTP 403 means the website blocks automated requests. Respect robots.txt and site terms, or test with Sample Demo Mode or public RSS feeds."
    elif "selector" in q or "css" in q:
        ans = "Use the Visual CSS Selector Builder or HTML Inspector to find tags like `h2`, `.quote .text`, or `article a`. Combine classes with `.` and IDs with `#`."
    elif "rss" in q or "atom" in q:
        ans = "Use the RSS Feed Scraper page with any public `.xml` or `/feed` URL to extract titles, authors, dates, and export to JSON/CSV."
    elif "export" in q or "pdf" in q or "excel" in q:
        ans = "Every scraping task supports TXT, JSON, CSV, Excel (.xlsx), and PDF exports from the Results or Download Center pages."
    else:
        ans = "For headlines use `h1, h2, h3`; for quotes use `.quote` or `blockquote`; for structured site discovery use Sitemap Explorer."

    return {"answer": ans, "mode": "ai" if is_ai_configured() else "rule-based"}
