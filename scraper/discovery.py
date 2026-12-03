import xml.etree.ElementTree as ET
from typing import Any, Dict, List
from urllib.parse import urlparse

from .text_cleaner import clean_text


def _strip_ns(tag: str) -> str:
    return tag.split("}", 1)[-1] if "}" in tag else tag


def parse_sitemap(xml_text: str, max_urls: int = 100) -> Dict[str, Any]:
    """Parse sitemap.xml or sitemap index and return discovered URLs with lastmod."""
    urls: List[Dict[str, str]] = []
    is_index = False
    try:
        root = ET.fromstring(xml_text.strip())
    except ET.ParseError as exc:
        return {"ok": False, "error": f"Invalid XML sitemap: {str(exc)}", "urls": [], "is_index": False}

    root_name = _strip_ns(root.tag).lower()
    if root_name == "sitemapindex":
        is_index = True

    for elem in root:
        tag = _strip_ns(elem.tag).lower()
        if tag in ("url", "sitemap"):
            loc = ""
            lastmod = ""
            for child in elem:
                cname = _strip_ns(child.tag).lower()
                if cname == "loc" and child.text:
                    loc = child.text.strip()
                elif cname == "lastmod" and child.text:
                    lastmod = child.text.strip()
            if loc:
                path = urlparse(loc).path.lower()
                category = "Blog/Article" if any(k in path for k in ("blog", "news", "post", "article")) else "Page"
                urls.append({"url": loc, "lastmod": lastmod or "N/A", "category": category})
        if len(urls) >= max_urls:
            break

    return {"ok": True, "is_index": is_index, "total": len(urls), "urls": urls}


def parse_rss_feed(xml_text: str, source_url: str, max_results: int = 25) -> Dict[str, Any]:
    """Parse RSS 2.0 or Atom feed XML and return structured entries."""
    try:
        root = ET.fromstring(xml_text.strip())
    except ET.ParseError as exc:
        return {"ok": False, "error": f"Invalid RSS/Atom XML: {str(exc)}", "entries": []}

    entries: List[Dict[str, Any]] = []
    root_name = _strip_ns(root.tag).lower()

    if root_name == "feed":  # Atom
        for entry in root:
            if _strip_ns(entry.tag).lower() != "entry":
                continue
            item: Dict[str, Any] = {"title": "", "author": "Unknown", "published_at": "", "description": "", "link": source_url}
            for child in entry:
                cname = _strip_ns(child.tag).lower()
                if cname == "title" and child.text:
                    item["title"] = clean_text(child.text)
                elif cname in ("summary", "content") and child.text:
                    item["description"] = clean_text(child.text)[:280]
                elif cname in ("updated", "published") and child.text:
                    item["published_at"] = clean_text(child.text)
                elif cname == "link" and child.attrib.get("href"):
                    item["link"] = child.attrib["href"]
                elif cname == "author":
                    for achild in child:
                        if _strip_ns(achild.tag).lower() == "name" and achild.text:
                            item["author"] = clean_text(achild.text)
            if item["title"]:
                entries.append(item)
            if len(entries) >= max_results:
                break
    else:  # RSS 2.0
        for elem in root.iter():
            if _strip_ns(elem.tag).lower() != "item":
                continue
            item = {"title": "", "author": "Unknown", "published_at": "", "description": "", "link": source_url}
            for child in elem:
                cname = _strip_ns(child.tag).lower()
                if cname == "title" and child.text:
                    item["title"] = clean_text(child.text)
                elif cname == "description" and child.text:
                    item["description"] = clean_text(child.text)[:280]
                elif cname in ("pubdate", "date") and child.text:
                    item["published_at"] = clean_text(child.text)
                elif cname in ("author", "creator") and child.text:
                    item["author"] = clean_text(child.text)
                elif cname == "link" and child.text:
                    item["link"] = child.text.strip()
            if item["title"]:
                entries.append(item)
            if len(entries) >= max_results:
                break

    return {"ok": True, "total": len(entries), "entries": entries}
