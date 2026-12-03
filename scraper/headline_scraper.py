from datetime import datetime, timezone
from typing import Any, Dict, List
from urllib.parse import urljoin, urlparse

from bs4 import BeautifulSoup

from .text_cleaner import clean_text, deduplicate_items


def _extract_pub_date(tag: Any, soup: BeautifulSoup) -> str | None:
    """Extract publication date from nearby <time> or page meta tags without fabricating."""
    parent = tag.parent
    for _ in range(3):
        if parent is None:
            break
        time_el = parent.find("time")
        if time_el:
            dt = time_el.get("datetime") or clean_text(time_el.get_text())
            if dt:
                return clean_text(str(dt))
        parent = parent.parent

    meta_time = soup.find("meta", attrs={"property": "article:published_time"}) or soup.find(
        "meta", attrs={"name": "pubdate"}
    )
    if meta_time and meta_time.get("content"):
        return clean_text(str(meta_time["content"]))
    return None


def extract_headlines(
    html: str,
    source_url: str,
    max_results: int = 25,
    css_selector: str | None = None,
) -> List[Dict[str, Any]]:
    """Extract technology or general headlines from HTML."""
    soup = BeautifulSoup(html, "lxml")
    domain = urlparse(source_url).netloc or source_url
    extracted_at = datetime.now(timezone.utc).isoformat()

    selector = css_selector.strip() if css_selector and css_selector.strip() else "h1, h2, h3"
    try:
        elements = soup.select(selector)
    except Exception:
        elements = soup.find_all(["h1", "h2", "h3"])

    raw_items: List[Dict[str, Any]] = []
    for el in elements:
        title = clean_text(el.get_text(" ", strip=True))
        if len(title) < 8:
            continue

        link_el = el.find("a", href=True) or (el if el.name == "a" and el.get("href") else None)
        if not link_el and el.parent and el.parent.name == "a" and el.parent.get("href"):
            link_el = el.parent

        article_url = urljoin(source_url, str(link_el["href"])) if link_el else source_url
        pub_date = _extract_pub_date(el, soup)

        raw_items.append(
            {
                "title": title,
                "url": article_url,
                "source": domain,
                "published_at": pub_date,
                "extracted_at": extracted_at,
                "tag": el.name,
            }
        )

    unique_items = deduplicate_items(raw_items, lambda item: item["title"])
    return unique_items[:max_results]
