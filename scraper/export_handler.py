import csv
import json
import os
from datetime import datetime, timezone
from typing import Any, Dict, List
from werkzeug.utils import secure_filename

EXPORTS_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "exports"))
os.makedirs(EXPORTS_DIR, exist_ok=True)


def _safe_export_path(task_id: str, fmt: str) -> str:
    """Build and validate a safe export file path inside EXPORTS_DIR."""
    safe_id = secure_filename(task_id) or "export"
    ext = fmt.lower().strip()
    if ext not in ("txt", "json", "csv", "xlsx", "pdf"):
        raise ValueError("Unsupported export format. Use txt, json, csv, xlsx, or pdf.")
    filename = f"scrapify_{safe_id}.{ext}"
    full_path = os.path.abspath(os.path.join(EXPORTS_DIR, filename))
    if not full_path.startswith(EXPORTS_DIR):
        raise ValueError("Invalid export path.")
    return full_path


def export_records(
    task_id: str,
    source_url: str,
    extraction_type: str,
    records: List[Dict[str, Any]],
    fmt: str,
    is_demo: bool = False,
) -> str:
    """Serialize extracted records to TXT, JSON, or CSV and return the file path."""
    path = _safe_export_path(task_id, fmt)
    ext = fmt.lower().strip()
    timestamp = datetime.now(timezone.utc).isoformat()

    if ext == "json":
        payload = {
            "project": "SCRAPIFY",
            "source": source_url,
            "extraction_type": extraction_type,
            "extracted_at": timestamp,
            "is_demo": is_demo,
            "total_records": len(records),
            "data": records,
        }
        with open(path, "w", encoding="utf-8") as f:
            json.dump(payload, f, indent=2, ensure_ascii=False)

    elif ext == "txt":
        lines = [
            "==================================================",
            "SCRAPIFY - Structured Extraction Export",
            f"Source: {source_url}",
            f"Type: {extraction_type}",
            f"Extracted At: {timestamp}",
            f"Demo Mode: {'Yes' if is_demo else 'No'}",
            f"Total Records: {len(records)}",
            "==================================================",
            "",
        ]
        for idx, item in enumerate(records, start=1):
            lines.append(f"[{idx}]")
            for k, v in item.items():
                if v is not None and v != "":
                    val_str = ", ".join(map(str, v)) if isinstance(v, list) else str(v)
                    lines.append(f"  {k}: {val_str}")
            lines.append("")
        with open(path, "w", encoding="utf-8") as f:
            f.write("\n".join(lines))

    elif ext == "csv":
        if not records:
            with open(path, "w", encoding="utf-8-sig", newline="") as f:
                f.write("message\nNo records extracted\n")
        else:
            fieldnames: List[str] = []
            for rec in records:
                for k in rec.keys():
                    if k not in fieldnames:
                        fieldnames.append(k)
            with open(path, "w", encoding="utf-8-sig", newline="") as f:
                writer = csv.DictWriter(f, fieldnames=fieldnames)
                writer.writeheader()
                for rec in records:
                    row = {
                        k: (", ".join(map(str, v)) if isinstance(v, list) else v)
                        for k, v in rec.items()
                    }
                    writer.writerow(row)

    elif ext == "xlsx":
        from openpyxl import Workbook

        wb = Workbook()
        ws = wb.active
        ws.title = "SCRAPIFY Export"
        if not records:
            ws.append(["Message"])
            ws.append(["No records extracted"])
        else:
            fieldnames = []
            for rec in records:
                for k in rec.keys():
                    if k not in fieldnames:
                        fieldnames.append(k)
            ws.append(fieldnames)
            for rec in records:
                ws.append([", ".join(map(str, rec.get(k))) if isinstance(rec.get(k), list) else str(rec.get(k, "") or "") for k in fieldnames])
        wb.save(path)

    elif ext == "pdf":
        from fpdf import FPDF

        pdf = FPDF()
        pdf.set_auto_page_break(auto=True, margin=15)
        pdf.add_page()
        pdf.set_font("Helvetica", "B", 16)
        pdf.cell(0, 10, "SCRAPIFY - Extraction Report", ln=True)
        pdf.set_font("Helvetica", "", 10)
        pdf.cell(0, 6, f"Source: {source_url[:80]}", ln=True)
        pdf.cell(0, 6, f"Type: {extraction_type} | Records: {len(records)}", ln=True)
        pdf.ln(4)
        for idx, rec in enumerate(records[:100], start=1):
            text_val = str(rec.get("title") or rec.get("quote") or rec.get("text") or rec.get("url") or "")
            safe_line = f"{idx}. {text_val}".encode("latin-1", "replace").decode("latin-1")
            pdf.multi_cell(0, 6, safe_line)
            pdf.ln(1)
        pdf.output(path)

    return path
