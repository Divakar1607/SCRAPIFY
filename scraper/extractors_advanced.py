from typing import Any, Dict, List
from urllib.parse import urljoin, urlparse

import requests
from bs4 import BeautifulSoup

from .request_handler import USER_AGENT, validate_public_url
from .text_cleaner import clean_text


def extract_article_metadata(html: str, source_url: str) -> Dict[str, Any]:
    """Extract article title, author, pubDate, description, keywords, OG tags, canonical URL, and language."""
    soup = BeautifulSoup(html, "lxml")

    def meta_val(*attrs_list: Dict[str, str]) -> str:
        for attrs in attrs_list:
            tag = soup.find("meta", attrs=attrs)
            if tag and tag.get("content"):
                return clean_text(str(tag["content"]))
        return ""

    title = meta_val({"property": "og:title"}, {"name": "twitter:title"})
    if not title and soup.title and soup.title.string:
        title = clean_text(soup.title.string)

    canonical_tag = soup.find("link", rel="canonical")
    canonical_url = str(canonical_tag["href"]) if canonical_tag and canonical_tag.get("href") else source_url
    lang = clean_text(str(soup.html.get("lang", ""))) if soup.html else ""

    return {
        "title": title or "Untitled",
        "author": meta_val({"name": "author"}, {"property": "article:author"}) or "Unknown",
        "published_at": meta_val({"property": "article:published_time"}, {"name": "pubdate"}, {"name": "date"}),
        "description": meta_val({"name": "description"}, {"property": "og:description"}),
        "keywords": meta_val({"name": "keywords"}),
        "og_type": meta_val({"property": "og:type"}),
        "og_image": meta_val({"property": "og:image"}),
        "canonical_url": canonical_url,
        "language": lang or "Unknown",
        "source": urlparse(source_url).netloc or source_url,
    }


def extract_images(html: str, source_url: str, max_results: int = 40) -> List[Dict[str, str]]:
    """Extract image URLs, alt text, and dimensions."""
    soup = BeautifulSoup(html, "lxml")
    images: List[Dict[str, str]] = []
    seen = set()
    for img in soup.find_all("img", src=True):
        src = urljoin(source_url, str(img["src"]))
        if src in seen:
            continue
        seen.add(src)
        images.append(
            {
                "src": src,
                "alt": clean_text(str(img.get("alt") or "")) or "[No alt]",
                "width": str(img.get("width") or "auto"),
                "height": str(img.get("height") or "auto"),
            }
        )
        if len(images) >= max_results:
            break
    return images


def extract_links(html: str, source_url: str, max_results: int = 60) -> List[Dict[str, str]]:
    """Extract and categorize internal and external links."""
    soup = BeautifulSoup(html, "lxml")
    base_domain = urlparse(source_url).netloc.lower()
    links: List[Dict[str, str]] = []
    seen = set()

    for a in soup.find_all("a", href=True):
        href = urljoin(source_url, str(a["href"]))
        parsed = urlparse(href)
        if parsed.scheme not in ("http", "https") or href in seen:
            continue
        seen.add(href)
        link_type = "internal" if parsed.netloc.lower() == base_domain else "external"
        links.append(
            {
                "text": clean_text(a.get_text(" ", strip=True))[:100] or "[No Text]",
                "href": href,
                "type": link_type,
            }
        )
        if len(links) >= max_results:
            break
    return links


def check_broken_links(links: List[Dict[str, str]], max_checks: int = 10) -> List[Dict[str, Any]]:
    """Safely check up to max_checks links for HTTP status codes."""
    results: List[Dict[str, Any]] = []
    for item in links[:max_checks]:
        url = item["href"]
        ok, err = validate_public_url(url)
        if not ok:
            results.append({**item, "status_code": None, "healthy": False, "detail": err})
            continue
        try:
            r = requests.head(url, headers={"User-Agent": USER_AGENT}, timeout=5, allow_redirects=True)
            results.append({**item, "status_code": r.status_code, "healthy": r.status_code < 400, "detail": f"HTTP {r.status_code}"})
        except requests.RequestException as exc:
            results.append({**item, "status_code": None, "healthy": False, "detail": str(exc)[:80]})
    return results


def analyze_structure(html: str) -> Dict[str, Any]:
    """Analyze HTML document structure and tag counts."""
    soup = BeautifulSoup(html, "lxml")
    return {
        "headings": len(soup.find_all(["h1", "h2", "h3", "h4", "h5", "h6"])),
        "paragraphs": len(soup.find_all("p")),
        "links": len(soup.find_all("a")),
        "images": len(soup.find_all("img")),
        "tables": len(soup.find_all("table")),
        "forms": len(soup.find_all("form")),
        "scripts": len(soup.find_all("script")),
    }
