from datetime import datetime, timezone
from typing import Any, Dict, List
from urllib.parse import urlparse

from bs4 import BeautifulSoup

from .text_cleaner import clean_text, deduplicate_items


def extract_quotes(
    html: str,
    source_url: str,
    max_results: int = 25,
    css_selector: str | None = None,
) -> List[Dict[str, Any]]:
    """Extract quotes, authors, and optional categories from HTML."""
    soup = BeautifulSoup(html, "lxml")
    domain = urlparse(source_url).netloc or source_url
    extracted_at = datetime.now(timezone.utc).isoformat()

    raw_items: List[Dict[str, Any]] = []

    if css_selector and css_selector.strip():
        try:
            containers = soup.select(css_selector.strip())
        except Exception:
            containers = []
    else:
        containers = soup.select(".quote, blockquote, [itemtype*='Quotation']")

    for block in containers:
        text_el = block.select_one(".text, [itemprop='text'], q, p")
        quote_text = clean_text(text_el.get_text(" ", strip=True) if text_el else block.get_text(" ", strip=True))
        quote_text = quote_text.strip("“”\"'")
        if len(quote_text) < 10:
            continue

        author_el = block.select_one(".author, small.author, cite, [itemprop='author'], footer")
        author = clean_text(author_el.get_text(" ", strip=True)) if author_el else "Unknown"
        if not author:
            author = "Unknown"

        tag_els = block.select(".tag, .tags a, [rel='tag']")
        categories = [clean_text(t.get_text()) for t in tag_els if clean_text(t.get_text())]

        raw_items.append(
            {
                "quote": quote_text,
                "author": author,
                "source": domain,
                "url": source_url,
                "categories": categories,
                "extracted_at": extracted_at,
            }
        )

    unique_items = deduplicate_items(raw_items, lambda item: item["quote"])
    return unique_items[:max_results]
