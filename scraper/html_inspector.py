from typing import Any, Dict, List
from urllib.parse import urljoin

from bs4 import BeautifulSoup

from .text_cleaner import clean_text


def inspect_html(html: str, source_url: str, css_selector: str | None = None, max_items: int = 40) -> Dict[str, Any]:
    """Inspect HTML structure: headings, paragraphs, links, images, and custom CSS selector matches."""
    soup = BeautifulSoup(html, "lxml")

    headings = [
        {"tag": h.name, "text": clean_text(h.get_text(" ", strip=True))}
        for h in soup.find_all(["h1", "h2", "h3", "h4"])
        if clean_text(h.get_text(" ", strip=True))
    ][:max_items]

    paragraphs = [
        clean_text(p.get_text(" ", strip=True))
        for p in soup.find_all("p")
        if len(clean_text(p.get_text(" ", strip=True))) >= 15
    ][:max_items]

    links = []
    for a in soup.find_all("a", href=True):
        text = clean_text(a.get_text(" ", strip=True)) or "[No Anchor Text]"
        href = urljoin(source_url, str(a["href"]))
        links.append({"text": text[:120], "href": href})
        if len(links) >= max_items:
            break

    images = []
    for img in soup.find_all("img", src=True):
        src = urljoin(source_url, str(img["src"]))
        alt = clean_text(str(img.get("alt") or "")) or "[No alt text]"
        images.append({"src": src, "alt": alt[:120]})
        if len(images) >= max_items:
            break

    custom_matches: List[Dict[str, Any]] = []
    selector_error = None
    if css_selector and css_selector.strip():
        try:
            matched = soup.select(css_selector.strip())[:max_items]
            for el in matched:
                custom_matches.append(
                    {
                        "tag": el.name,
                        "text": clean_text(el.get_text(" ", strip=True)),
                        "classes": " ".join(el.get("class", [])) if el.get("class") else "",
                        "html": str(el)[:400],
                    }
                )
        except Exception as exc:
            selector_error = f"Invalid CSS selector: {str(exc)}"

    title_tag = soup.title.string.strip() if soup.title and soup.title.string else "Untitled Page"
    pretty_snippet = soup.prettify()[:12000]

    return {
        "page_title": clean_text(title_tag),
        "counts": {
            "headings": len(headings),
            "paragraphs": len(paragraphs),
            "links": len(links),
            "images": len(images),
            "custom_matches": len(custom_matches),
        },
        "headings": headings,
        "paragraphs": paragraphs,
        "links": links,
        "images": images,
        "custom_matches": custom_matches,
        "selector_error": selector_error,
        "html_preview": pretty_snippet,
    }
