import json
import os
import threading
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List

BASE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
DATA_DIR = os.path.join(BASE_DIR, "data")
os.makedirs(DATA_DIR, exist_ok=True)

_LOCK = threading.Lock()


def _path(name: str) -> str:
    return os.path.join(DATA_DIR, name)


def read_list(filename: str) -> List[Dict[str, Any]]:
    p = _path(filename)
    with _LOCK:
        if not os.path.exists(p):
            return []
        try:
            with open(p, "r", encoding="utf-8") as f:
                data = json.load(f)
                return data if isinstance(data, list) else []
        except Exception:
            return []


def write_list(filename: str, data: List[Dict[str, Any]]) -> None:
    p = _path(filename)
    with _LOCK:
        with open(p, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)


def append_item(filename: str, item: Dict[str, Any]) -> Dict[str, Any]:
    items = read_list(filename)
    items.append(item)
    write_list(filename, items)
    return item


def read_dict(filename: str, default: Dict[str, Any] | None = None) -> Dict[str, Any]:
    p = _path(filename)
    with _LOCK:
        if not os.path.exists(p):
            return dict(default or {})
        try:
            with open(p, "r", encoding="utf-8") as f:
                data = json.load(f)
                return data if isinstance(data, dict) else dict(default or {})
        except Exception:
            return dict(default or {})


def write_dict(filename: str, data: Dict[str, Any]) -> None:
    p = _path(filename)
    with _LOCK:
        with open(p, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)


def add_notification(title: str, message: str, level: str = "info") -> Dict[str, Any]:
    return append_item(
        "notifications.json",
        {
            "id": uuid.uuid4().hex[:10],
            "title": title,
            "message": message,
            "level": level,
            "read": False,
            "created_at": datetime.now(timezone.utc).isoformat(),
        },
    )


def add_audit_log(action: str, detail: str, status: str = "success") -> Dict[str, Any]:
    return append_item(
        "audit_logs.json",
        {
            "id": uuid.uuid4().hex[:10],
            "action": action,
            "detail": detail,
            "status": status,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        },
    )
