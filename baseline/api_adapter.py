#!/usr/bin/env python3
"""Deterministic local read-only adapter for the pinned public AIC dataset.

This is a baseline-reproduction component for running the original artic.edu
Laravel application without contacting the production API. It implements the
small subset of the API contract used by the original public rendering paths,
backed exclusively by the pinned api-data snapshot.

It is NOT part of either Nift migration and is kept outside them.
"""
from __future__ import annotations

import argparse
import concurrent.futures
import json
import mimetypes
import os
import re
import threading
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA_ROOT = Path(os.environ.get("ARTIC_DATA_DIR", str(ROOT / ".data")))
DATA = (DATA_ROOT if (DATA_ROOT / "json").exists() else DATA_ROOT / "artic-api-data") / "json"
LOG = ROOT / "generated/api-adapter-requests.log"
LOG.parent.mkdir(parents=True, exist_ok=True)

RESOURCE_DIRS = {
    "artworks": "artworks",
    "deaccessions": "artworks",
    "agents": "agents",
    "artists": "agents",
    "galleries": "galleries",
    "exhibitions": "exhibitions",
    "departments": "category-terms",
    "category-terms": "category-terms",
    "terms": "category-terms",
    "categories": "category-terms",
    "images": "images",
    "places": "places",
    "artwork-types": "artwork-types",
    "agent-types": "agent-types",
    "agent-roles": "agent-roles",
    "artwork-date-qualifiers": "artwork-date-qualifiers",
    "artwork-place-qualifiers": "artwork-place-qualifiers",
    "articles": "articles",
    "events": "events",
    "event-occurrences": "event-occurrences",
    "event-programs": "event-programs",
    "highlights": "highlights",
    "generic-pages": "generic-pages",
    "landing-pages": "landing-pages",
    "press-releases": "press-releases",
    "printed-publications": "printed-publications",
    "digital-publications": "digital-publications",
    "digital-publication-articles": "digital-publication-articles",
    "educator-resources": "educator-resources",
    "sounds": "sounds",
    "videos": "videos",
    "texts": "texts",
    "products": "products",
    "sections": "sections",
    "sites": "sites",
}

ART_INDEX = None
ART_INDEX_LOCK = threading.Lock()


def load_json(path: Path):
    with path.open("rb") as f:
        return json.load(f)


def record_path(resource: str, rid: str) -> Path | None:
    d = RESOURCE_DIRS.get(resource)
    if not d:
        return None
    p = DATA / d / f"{rid}.json"
    return p if p.exists() else None


def record_exists(resource: str, rid: str) -> bool:
    return record_path(resource, rid) is not None


def enrich_artwork(rec: dict) -> dict:
    rec = dict(rec)
    rec.setdefault("is_deaccessioned", bool(rec.get("fiscal_year_deaccession")))
    ids = rec.get("artist_ids") or ([rec["artist_id"]] if rec.get("artist_id") else [])
    titles = rec.get("artist_titles") or ([rec["artist_title"]] if rec.get("artist_title") else [])
    pivots = []
    for i, aid in enumerate(ids):
        title = titles[i] if i < len(titles) else ""
        pivots.append({
            "id": i + 1,
            "artist_id": aid,
            "artist_title": title,
            "role_id": 219,
            "role_title": "Artist",
            "is_preferred": i == 0,
            "preferred": i == 0,
            "position": i + 1,
        })
    rec["artist_pivots"] = pivots
    rec.setdefault("place_pivots", [])
    rec.setdefault("dates", [])
    rec.setdefault("artwork_website_url", None)
    rec.setdefault("off_view_display", None)
    return rec


def enrich_record(resource: str, rec: dict) -> dict:
    if resource in ("artworks", "deaccessions") or rec.get("api_model") == "artworks":
        return enrich_artwork(rec)
    return rec


def _load_art_index_chunk(paths):
    out = []
    fields = (
        "id", "api_model", "title", "artist_title", "artist_ids", "artist_titles",
        "department_id", "department_title", "gallery_id", "is_public_domain",
        "is_on_view", "date_start", "date_end", "classification_ids", "style_ids",
        "subject_ids", "material_ids", "technique_ids", "theme_ids", "image_id",
        "is_deaccessioned", "fiscal_year_deaccession", "main_reference_number",
        "date_display", "thumbnail", "is_boosted", "api_link", "updated_at",
    )
    for p in paths:
        try:
            d = json.load(open(p, "rb"))
            row = {k: d.get(k) for k in fields}
            row["is_deaccessioned"] = bool(d.get("fiscal_year_deaccession"))
            out.append(row)
        except Exception:
            pass
    return out


def art_index():
    global ART_INDEX
    if ART_INDEX is None:
        with ART_INDEX_LOCK:
            if ART_INDEX is None:
                files = sorted((DATA / "artworks").glob("*.json"))
                rows = []
                with concurrent.futures.ThreadPoolExecutor(max_workers=8) as ex:
                    for chunk in ex.map(_load_art_index_chunk, [files[i:i + 500] for i in range(0, len(files), 500)]):
                        rows.extend(chunk)
                rows_by_id = {str(r["id"]): r for r in rows}
                ART_INDEX = rows_by_id
    return ART_INDEX


def parse_params(handler):
    parsed = urllib.parse.urlsplit(handler.path)
    qs = urllib.parse.parse_qs(parsed.query, keep_blank_values=True)
    params = {}
    if "params" in qs and qs["params"]:
        try:
            params.update(json.loads(urllib.parse.unquote(qs["params"][0])))
        except Exception:
            pass
    for k, vals in qs.items():
        if k == "params":
            continue
        v = vals[0] if vals else ""
        if k in params:
            continue
        if "," in v and k in ("ids", "fields", "include", "resources"):
            params[k] = [x for x in v.split(",") if x]
        else:
            params[k] = v
    return parsed.path, params


def collect_terms(obj, out):
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k == "term" and isinstance(v, dict):
                out.append(v)
            elif k == "terms" and isinstance(v, dict):
                out.append(v)
            elif k == "range" and isinstance(v, dict):
                out.append({"__range__": v})
            elif isinstance(v, (dict, list)):
                collect_terms(v, out)
    elif isinstance(obj, list):
        for x in obj:
            collect_terms(x, out)


def artwork_search(params):
    idx = art_index()
    rows = list(idx.values())
    query = params.get("query")
    if isinstance(query, str):
        try:
            query = json.loads(query)
        except Exception:
            query = None
    terms = []
    if isinstance(query, (dict, list)):
        collect_terms(query, terms)
    qtext = (params.get("q") or "").strip().lower()
    if qtext:
        terms.append({"__q__": qtext})
    for t in terms:
        if "__q__" in t:
            q = t["__q__"]
            rows = [r for r in rows if q in " ".join(str(x) for x in [r.get("title"), r.get("artist_title"), r.get("main_reference_number")] if x).lower()]
            continue
        if "__range__" in t:
            for field, cond in t["__range__"].items():
                if not isinstance(cond, dict):
                    continue
                def ok(r):
                    val = r.get(field)
                    if val is None:
                        return False
                    for op, bound in cond.items():
                        if bound == "now":
                            bound = "2026-12-13"
                        if op == "gte" and str(val) < str(bound):
                            return False
                        if op == "lte" and str(val) > str(bound):
                            return False
                        if op == "gt" and str(val) <= str(bound):
                            return False
                        if op == "lt" and str(val) >= str(bound):
                            return False
                    return True
                rows = [r for r in rows if ok(r)]
            continue
        for field, val in t.items():
            if field in ("department_id", "gallery_id", "artist_ids", "artist_title", "is_public_domain", "is_on_view", "classification_ids", "style_ids", "subject_ids", "material_ids", "technique_ids", "theme_ids"):
                def match(r):
                    v = r.get(field)
                    if isinstance(val, list):
                        vals = set(str(x) for x in val)
                        if isinstance(v, list):
                            return any(str(x) in vals for x in v)
                        return str(v) in vals
                    if isinstance(v, list):
                        return str(val) in [str(x) for x in v]
                    return str(v) == str(val)
                rows = [r for r in rows if match(r)]
            elif field == "id":
                vals = set(str(x) for x in (val if isinstance(val, list) else [val]))
                rows = [r for r in rows if str(r["id"]) in vals]
    # sort support
    sort = params.get("sort")
    if isinstance(sort, str):
        try:
            sort = json.loads(sort)
        except Exception:
            sort = None
    # default deterministic
    rows.sort(key=lambda r: int(r["id"]))
    total = len(rows)
    try:
        page = int(params.get("page") or 1)
    except Exception:
        page = 1
    try:
        limit = int(params.get("limit") or params.get("size") or 20)
    except Exception:
        limit = 20
    if limit <= 0:
        page_rows = []
    else:
        start = max(0, (page - 1) * limit)
        page_rows = rows[start:start + limit]
    fields = params.get("fields")
    if isinstance(fields, str):
        wanted = [x.strip() for x in fields.split(",") if x.strip()]
    else:
        wanted = None
    data = []
    for r in page_rows:
        if wanted:
            item = {k: r.get(k) for k in wanted if k in r}
            item.setdefault("id", r.get("id"))
            item.setdefault("api_model", "artworks")
        else:
            item = dict(r)
        data.append(item)
    return {
        "data": data,
        "pagination": {"total": total, "per_page": limit, "current_page": page, "last_page": max(1, (total + max(limit, 1) - 1) // max(limit, 1))},
        "aggregations": [],
        "config": {"iiif_url": "https://www.artic.edu/iiif/2", "website_url": "https://www.artic.edu"},
    }


def list_records(resource: str, params: dict):
    d = RESOURCE_DIRS.get(resource)
    if not d:
        return {"data": [], "pagination": {"total": 0, "per_page": 0, "current_page": 1, "last_page": 1}, "config": {"iiif_url": "https://www.artic.edu/iiif/2", "website_url": "https://www.artic.edu"}}
    ids = params.get("ids")
    if isinstance(ids, str):
        ids = [x for x in ids.split(",") if x]
    if ids:
        data = []
        for rid in ids:
            p = DATA / d / f"{rid}.json"
            if p.exists():
                data.append(enrich_record(resource, load_json(p)))
        return {"data": data, "pagination": {"total": len(data), "per_page": len(data) or 1, "current_page": 1, "last_page": 1}, "config": {}}
    # filtered lists for categories/departments etc
    if resource in ("departments", "categories"):
        rows = []
        for p in sorted((DATA / "category-terms").glob("PC-*.json")):
            x = load_json(p)
            if x.get("subtype") == "department" and x.get("parent_id") is None:
                rows.append(x)
        return {"data": rows, "pagination": {"total": len(rows), "per_page": len(rows) or 1, "current_page": 1, "last_page": 1}, "config": {}}
    rows = []
    for p in sorted((DATA / d).glob("*.json")):
        rows.append(enrich_record(resource, load_json(p)))
        if len(rows) >= int(params.get("limit") or 100):
            break
    return {"data": rows, "pagination": {"total": len(rows), "per_page": len(rows) or 1, "current_page": 1, "last_page": 1}, "config": {}}


def handle_api(path, params):
    m = re.match(r"^/api/v1/([^/]+)(?:/([^/]+))?$", path)
    if not m:
        if re.match(r"^/ai/v1/artworks/\d+/nearest", path):
            return 200, {"items": []}
        if path.startswith("/iiif/"):
            return 404, {"error": "not found", "status": 404}
        return 404, {"error": "not found", "status": 404}
    resource, sub = m.group(1), m.group(2)
    if resource == "search" or sub == "search":
        if resource == "artworks" or (resource == "search" and "artworks" in str(params.get("resources", ""))):
            return 200, artwork_search(params)
        return 200, {"data": [], "pagination": {"total": 0, "per_page": 0, "current_page": 1, "last_page": 1}, "aggregations": [], "config": {}}
    if resource == "msuggest" or sub == "msuggest" or resource == "autocomplete":
        return 200, {"data": [], "config": {}}
    if sub and sub not in ("search", "msearch"):
        # Single record lookup; numeric/string id.
        p = record_path(resource, sub)
        if not p:
            return 404, {"error": "Not found", "status": 404, "detail": f"{resource}/{sub} not found in local dataset adapter"}
        rec = enrich_record(resource, load_json(p))
        return 200, {"data": rec, "config": {"iiif_url": "https://www.artic.edu/iiif/2", "website_url": "https://www.artic.edu"}}
    return 200, list_records(resource, params)


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version = "AicDatasetAdapter/1.0"

    def log_message(self, fmt, *args):
        if os.environ.get("ADAPTER_LOG"):
            with LOG.open("a") as f:
                f.write("%s\n" % (fmt % args))

    def do_GET(self):
        self.respond()

    def do_POST(self):
        length = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(length) if length else b""
        if body:
            try:
                data = json.loads(body)
                if isinstance(data, dict):
                    self.server._post_params = data
            except Exception:
                self.server._post_params = {}
        self.respond()

    def respond(self):
        if os.environ.get("ADAPTER_LOG"):
            with LOG.open("a") as f:
                f.write(f"{self.command} {self.path}\n")
        path, params = parse_params(self)
        if getattr(self.server, "_post_params", None):
            params.update(self.server._post_params)
            self.server._post_params = None
        status, payload = handle_api(path, params)
        body = json.dumps(payload, separators=(",", ":")).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=18082)
    ap.add_argument("--host", default="127.0.0.1")
    args = ap.parse_args()
    print("building artwork index...", flush=True)
    t = time.time()
    art_index()
    print(f"index ready: {len(ART_INDEX)} artworks in {time.time()-t:.1f}s", flush=True)
    httpd = ThreadingHTTPServer((args.host, args.port), Handler)
    print(f"dataset adapter on http://{args.host}:{args.port}", flush=True)
    httpd.serve_forever()


if __name__ == "__main__":
    main()
