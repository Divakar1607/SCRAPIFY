import difflib
from typing import Any, Dict, List


def compare_text_lists(old_items: List[str], new_items: List[str]) -> Dict[str, Any]:
    """Compare two lists of extracted strings and return added, removed, and unchanged counts."""
    old_set = set(old_items)
    new_set = set(new_items)

    added = [x for x in new_items if x not in old_set]
    removed = [x for x in old_items if x not in new_set]
    unchanged = [x for x in new_items if x in old_set]

    diff_lines = list(
        difflib.unified_diff(
            old_items[:50],
            new_items[:50],
            fromfile="Previous Snapshot",
            tofile="Current Snapshot",
            lineterm="",
        )
    )

    return {
        "added": added,
        "removed": removed,
        "unchanged_count": len(unchanged),
        "added_count": len(added),
        "removed_count": len(removed),
        "has_changes": bool(added or removed),
        "diff_preview": "\n".join(diff_lines[:80]),
    }
