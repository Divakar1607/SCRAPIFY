import html
import re
from typing import Callable, Iterable, List, TypeVar

T = TypeVar("T")

_TAG_RE = re.compile(r"<[^>]+>")
_WHITESPACE_RE = re.compile(r"\s+")
_CONTROL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


def clean_text(raw: str | None) -> str:
    """Decode HTML entities, strip residual tags, and normalize whitespace."""
    if not raw:
        return ""
    text = html.unescape(raw)
    text = _TAG_RE.sub(" ", text)
    text = _CONTROL_RE.sub("", text)
    text = _WHITESPACE_RE.sub(" ", text).strip()
    return text


def deduplicate_items(items: Iterable[T], key_fn: Callable[[T], str]) -> List[T]:
    """Remove duplicate items while preserving original order."""
    seen: set[str] = set()
    result: List[T] = []
    for item in items:
        key = key_fn(item).strip().lower()
        if not key or key in seen:
            continue
        seen.add(key)
        result.append(item)
    return result
