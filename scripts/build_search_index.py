#!/usr/bin/env python3
"""Compact row-array search index builder for artic-agent.

Output format: {"f":[field names],"r":[[values...], ...]}. Fixed field order
allows the browser to filter rows without materialising object copies, and
removes repeated keys from the 140k-record artwork index.
"""
from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "generated/search"
OUT = ROOT / "public/search-data"

SPECS = {
    "artworks": ["id", "title", "url", "date_display", "artist_title", "artist_ids", "department_id", "department_title", "classification_ids", "style_ids", "subject_ids", "material_ids", "technique_ids", "theme_ids", "gallery_ids", "flags", "date_start", "main_reference_number", "artwork_type_title", "image", "image_alt", "classification_titles", "style_titles", "subject_titles"],
    "artists": ["id", "title", "url", "slug", "description", "agent_type_title", "birth_date", "death_date", "artwork_count"],
    "exhibitions": ["id", "title", "url", "status", "date_display", "summary", "start", "end", "state"],
    "events": ["id", "title", "url", "date_display", "start", "short_description", "location", "is_free"],
    "articles": ["id", "title", "url", "summary"],
    "pages": ["id", "title", "url", "summary"],
    "publications": ["id", "title", "url", "summary", "kind"],
    "press": ["id", "title", "url", "summary"],
    "educator": ["id", "title", "url", "summary"],
    "highlights": ["id", "title", "url", "summary"],
}


def compact(fam, rec):
    if fam == "artworks":
        flags = (1 if rec.get("is_public_domain") else 0) | (2 if rec.get("is_on_view") else 0) | (4 if rec.get("is_deaccessioned") else 0)
        return [rec.get("id"), rec.get("title") or "", rec.get("url") or "", rec.get("date_display") or "",
                rec.get("artist_title") or "", rec.get("artist_ids") or [], rec.get("department_id"),
                rec.get("department_title") or "", rec.get("classification_ids") or [], rec.get("style_ids") or [],
                rec.get("subject_ids") or [], rec.get("material_ids") or [], rec.get("technique_ids") or [],
                rec.get("theme_ids") or [], rec.get("gallery_ids") or [], flags, rec.get("date_start"),
                rec.get("main_reference_number") or "", rec.get("artwork_type_title") or "",
                rec.get("image"), rec.get("image_alt") or "", rec.get("classification_titles") or [],
                rec.get("style_titles") or [], rec.get("subject_titles") or []]
    spec = SPECS[fam]
    row = []
    for key in spec:
        v = rec.get(key)
        if v is None:
            v = ""
        row.append(v)
    return row


def build(families=None, report=True):
    t0 = time.perf_counter()
    OUT.mkdir(parents=True, exist_ok=True)
    counts = {}
    total_bytes = 0
    for fam in (families or list(SPECS)):
        src = SRC / f"{fam}.jsonl"
        dest = OUT / f"{fam}.json"
        if not src.exists():
            continue
        rows = []
        with src.open(encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line:
                    rows.append(compact(fam, json.loads(line)))
        payload = json.dumps({"f": SPECS[fam], "r": rows}, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        if not dest.exists() or dest.read_bytes() != payload:
            tmp = dest.with_name(f".tmp_{fam}.json")
            tmp.write_bytes(payload)
            tmp.replace(dest)
        counts[fam] = len(rows)
        total_bytes += len(payload)
    result = {"families": counts, "records": sum(counts.values()), "bytes": total_bytes,
              "format": "compact-row-arrays-v1", "seconds": round(time.perf_counter() - t0, 3)}
    if report:
        p = ROOT / "generated/search-index-report.json"
        p.parent.mkdir(exist_ok=True)
        p.write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))
    return result


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--families", nargs="*")
    args = ap.parse_args()
    build(families=args.families)
