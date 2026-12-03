from typing import Any, Dict, List
from urllib.parse import urlparse

from scraper.text_cleaner import clean_text, deduplicate_items


def validate_records(records: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Validate extracted records and compute a Data Quality Score (0-100)."""
    if not records:
        return {
            "total": 0,
            "missing_fields": 0,
            "invalid_urls": 0,
            "duplicates": 0,
            "quality_score": 0,
        }

    missing_fields = 0
    invalid_urls = 0
    seen = set()
    duplicates = 0

    for rec in records:
        main_val = clean_text(str(rec.get("title") or rec.get("quote") or rec.get("text") or ""))
        if not main_val:
            missing_fields += 1
        key = main_val.lower()
        if key in seen:
            duplicates += 1
        else:
            seen.add(key)

        url = rec.get("url") or rec.get("href") or rec.get("link") or ""
        if url:
            parsed = urlparse(str(url))
            if parsed.scheme not in ("http", "https") or not parsed.netloc:
                invalid_urls += 1

    penalties = (missing_fields * 10) + (invalid_urls * 8) + (duplicates * 5)
    score = max(0, min(100, 100 - penalties))
    return {
        "total": len(records),
        "missing_fields": missing_fields,
        "invalid_urls": invalid_urls,
        "duplicates": duplicates,
        "quality_score": score,
    }


def clean_dataset(records: List[Dict[str, Any]], remove_dups: bool = True, drop_empty: bool = True) -> List[Dict[str, Any]]:
    """Clean all string fields in a dataset, optionally dropping empty and duplicate records."""
    cleaned: List[Dict[str, Any]] = []
    for rec in records:
        new_rec = {}
        for k, v in rec.items():
            if isinstance(v, str):
                new_rec[k] = clean_text(v)
            else:
                new_rec[k] = v
        if drop_empty:
            main_val = new_rec.get("title") or new_rec.get("quote") or new_rec.get("text") or ""
            if not str(main_val).strip():
                continue
        cleaned.append(new_rec)

    if remove_dups:
        cleaned = deduplicate_items(
            cleaned,
            lambda r: str(r.get("title") or r.get("quote") or r.get("text") or ""),
        )
    return cleaned
