#!/usr/bin/env python3
"""Reproducible baseline export harness for the original artic.edu Laravel app.

The original production site renders dynamically from Laravel + Twill + the
museum API. This harness drives the unmodified rendering paths through a local
read-only dataset adapter and records status, HTML hashes and representative
fixtures. It supports the complete canonical route inventory, though only
API-model-backed route families can be rendered faithfully with the public
dataset (artworks, artists, galleries, departments, exhibitions; collection
listing is also API-backed). Twill-only CMS routes require the private database.
"""
from __future__ import annotations

import argparse
import concurrent.futures
import hashlib
import html
import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TITLE_RE = re.compile(r"<title[^>]*>(.*?)</title>", re.S | re.I)
CANON_RE = re.compile(r'<link[^>]+rel=["\']canonical["\'][^>]*href=["\']([^"\']*)["\']', re.I)
DESC_RE = re.compile(r'<meta[^>]+name=["\']description["\'][^>]*content=["\']([^"\']*)["\']', re.I)
WS = re.compile(r"\s+")


def fetch(base, route, timeout):
    url = base + urllib.parse.quote(route["url"], safe="/%:@!$&'()*+,;=-._~")
    req = urllib.request.Request(url, headers={"User-Agent": "NiftLabsBaselineExport/1.0", "Accept": "text/html"})
    t0 = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            data = r.read()
            status = r.status
    except urllib.error.HTTPError as e:
        data = e.read()
        status = e.code
    except Exception as e:
        data = b""
        status = -1
        err = str(e)
    else:
        err = None
    ms = round((time.perf_counter() - t0) * 1000, 2)
    text = data.decode("utf-8", "replace")
    tm = TITLE_RE.search(text)
    cm = CANON_RE.search(text)
    dm = DESC_RE.search(text)
    rec = {
        "name": route["name"],
        "url": route["url"],
        "family": route["family"],
        "status": status,
        "elapsed_ms": ms,
        "bytes": len(data),
        "sha256": hashlib.sha256(data).hexdigest(),
        "title": html.unescape(WS.sub(" ", tm.group(1)).strip()) if tm else "",
        "canonical": cm.group(1) if cm else "",
        "description": html.unescape(dm.group(1)) if dm else "",
    }
    if err:
        rec["error"] = err
    return rec, data


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base-url", default="http://127.0.0.1:18083")
    ap.add_argument("--routes-file", required=True)
    ap.add_argument("--families", default="artworks,artists,galleries,departments,exhibitions,collection")
    ap.add_argument("--limit-per-family", type=int, default=0, help="0 = all selected routes")
    ap.add_argument("--sample-stride", type=int, default=0, help="stride sample instead of per-family head")
    ap.add_argument("--out-dir", default=str(ROOT / "exports/baseline-sample"))
    ap.add_argument("--save-html", action="store_true")
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--timeout", type=int, default=60)
    args = ap.parse_args()
    routes = [json.loads(l) for l in Path(args.routes_file).read_text().splitlines() if l.strip()]
    fams = set(args.families.split(",")) if args.families else None
    if fams:
        routes = [r for r in routes if r["family"] in fams]
    if args.sample_stride and args.sample_stride > 1:
        routes = routes[::args.sample_stride]
    if args.limit_per_family:
        by = {}
        selected = []
        for r in routes:
            c = by.get(r["family"], 0)
            if c < args.limit_per_family:
                selected.append(r)
                by[r["family"]] = c + 1
        routes = selected
    out = Path(args.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    if args.save_html:
        (out / "html").mkdir(exist_ok=True)
    t0 = time.perf_counter()
    results = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=args.workers) as ex:
        futs = {ex.submit(fetch, args.base_url, r, args.timeout): r for r in routes}
        for i, fut in enumerate(concurrent.futures.as_completed(futs), 1):
            r = futs[fut]
            rec, data = fut.result()
            results.append(rec)
            if args.save_html and data:
                rel = r["name"].replace("/", "__")[:180] + ".html"
                (out / "html" / rel).write_bytes(data)
                rec["html_file"] = "html/" + rel
            if i % 100 == 0:
                print(f"exported {i}/{len(routes)}", flush=True)
    results.sort(key=lambda r: (r["family"], r["name"]))
    elapsed = time.perf_counter() - t0
    statuses = Counter(str(r["status"]) for r in results)
    by_fam = Counter(r["family"] for r in results)
    times = sorted(r["elapsed_ms"] for r in results)
    manifest = {
        "harness": "original artic.edu Laravel through local deterministic dataset adapter",
        "base_url": args.base_url,
        "route_inventory": args.routes_file,
        "requested_routes": len(routes),
        "exported_routes": len(results),
        "families": dict(by_fam),
        "status_counts": dict(statuses),
        "elapsed_seconds": round(elapsed, 3),
        "requests_per_second": round(len(results) / elapsed, 2) if elapsed else None,
        "latency_ms": {
            "min": times[0] if times else None,
            "median": times[len(times) // 2] if times else None,
            "p95": times[int(len(times) * 0.95)] if times else None,
            "max": times[-1] if times else None,
            "mean": round(sum(times) / len(times), 2) if times else None,
        },
        "routes": results,
        "limitations": [
            "Only API-model-backed route families can be faithfully rendered from the public dataset.",
            "Twill-only CMS pages, landing/home pages, articles, events, highlights, forms, tickets, search facets and authenticated/kiosk features require the private production database/services and are unavailable.",
            "Artwork images are referenced through the original DAMS/IIIF URL template and are not fetched or checked here; the production image host blocks cross-origin/bot access.",
            "API cache settings: see baseline README (the same original Laravel API cache layer is used).",
        ],
    }
    (out / "export-manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    print(json.dumps({k: v for k, v in manifest.items() if k != "routes"}, indent=2))


if __name__ == "__main__":
    main()
