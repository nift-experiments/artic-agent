#!/usr/bin/env python3
"""Functional verification for a migrated site and optional cross-migration comparison.

Checks every generated route: output presence, metadata, basic accessibility
structure, template leftovers, source-context content markers, internal links
and asset existence. With --compare, also compares the canonical route set,
redirects, rewrites and all extracted titles/canonical/description metadata.
"""
from __future__ import annotations

import argparse
import concurrent.futures
import gzip
import html
import json
import os
import re
import sys
import time
import urllib.parse
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PUBLIC = ROOT / "public"
GEN = ROOT / "generated"
FAMILIES_ALL = None

TITLE_RE = re.compile(r"<title[^>]*>(.*?)</title>", re.S | re.I)
CANON_RE = re.compile(r'<link[^>]+rel=["\']canonical["\'][^>]*href=["\']([^"\']*)["\']|<link[^>]+href=["\']([^"\']*)["\'][^>]*rel=["\']canonical["\']', re.I)
DESC_RE = re.compile(r'<meta[^>]+name=["\']description["\'][^>]*content=["\']([^"\']*)["\']|<meta[^>]+content=["\']([^"\']*)["\'][^>]*name=["\']description["\']', re.I)
H1_RE = re.compile(r"<h1[\s>]", re.I)
LANG_RE = re.compile(r"<html[^>]+lang=[\"']([^\"']+)[\"']", re.I)
VIEW_RE = re.compile(r'<meta[^>]+name=["\']viewport["\']', re.I)
LINK_RE = re.compile(r"""(?:href|src)=["']([^"']+)["']""", re.I)
IMG_RE = re.compile(r"<img\b", re.I)
REMOTE_IMG_RE = re.compile(r"<img\b[^>]*\bsrc=[\"']https?://", re.I)
TAG_RE = re.compile(r"<[^>]+>")
WS_RE = re.compile(r"\s+")


def strip_html(s):
    return WS_RE.sub(" ", html.unescape(TAG_RE.sub(" ", s or ""))).strip()


RAW_ENDPOINTS = {
    "artworks": "artworks",
    "artists": "agents",
    "galleries": "galleries",
    "departments": "category-terms",
    "exhibitions": "exhibitions",
    "events": "events",
    "article": "articles",
    "highlight": "highlights",
    "press_release": "press-releases",
    "printed_publication": "printed-publications",
    "educator_resource": "educator-resources",
    "generic_page": "generic-pages",
    "digital_publications": "digital-publications",
    "digital_publication_articles": "digital-publication-articles",
}


def check_raw_fields(root, fam, ctx, plain_page, issues):
    endpoint = RAW_ENDPOINTS.get(fam)
    if not endpoint:
        return False
    rid = ctx.get("id")
    if rid is None:
        return False
    raw_path = root / ".data/artic-api-data/json" / endpoint / f"{rid}.json"
    if not raw_path.exists():
        issues.append(f"raw dataset file missing ({endpoint}/{rid}.json)")
        return True
    try:
        raw = json.loads(raw_path.read_text())
    except Exception:
        issues.append(f"invalid raw dataset JSON ({endpoint}/{rid}.json)")
        return True

    def need(text, label, prefix=40):
        t = strip_html(str(text or ""))
        if not t:
            return
        probe = t[:prefix]
        if probe and probe not in plain_page:
            issues.append(f"raw {label} text not found in page")

    def norm_title(t):
        t = re.sub(r"\s*([()—–])\s*", r"\1", t)
        return re.sub(r"\s+([,.;:])", r"\1", t)
    if raw.get("title"):
        raw_title = strip_html(raw["title"])
        raw_title_norm = norm_title(raw_title)
        if raw_title_norm and raw_title_norm not in norm_title(plain_page):
            issues.append("raw title text not found in page")
    if fam == "artworks":
        need(raw.get("main_reference_number"), "reference number", 40)
        need(raw.get("date_display"), "date", 40)
        need(raw.get("description"), "description", 45)
    elif fam == "artists":
        need(raw.get("description"), "description", 45)
    elif fam == "exhibitions":
        need(raw.get("short_description"), "short description", 45)
    elif fam == "events":
        need(raw.get("description") or raw.get("short_description") or raw.get("list_description"), "description", 45)
    elif fam in {"article", "highlight", "press_release", "printed_publication", "educator_resource", "generic_page", "digital_publications", "digital_publication_articles"}:
        need(raw.get("copy"), "body", 45)
    return True


def load_maps(root):
    routes = []
    with (root / "generated/routes.jsonl").open() as f:
        for line in f:
            if line.strip():
                routes.append(json.loads(line))
    redirects = json.loads((root / "generated/redirects.json").read_text()) if (root / "generated/redirects.json").exists() else []
    rewrites = json.loads((root / "generated/rewrites.json").read_text()) if (root / "generated/rewrites.json").exists() else {}
    return routes, redirects, rewrites


def check_worker(args):
    root, r = args
    root = Path(root)
    public = root / "public"
    name = r["name"]
    url = r["url"]
    fam = r["family"]
    path = public / (name + ".html")
    issues = []
    if not path.exists():
        return {"name": name, "url": url, "family": fam, "missing": True, "issues": ["missing output"], "size": 0}
    raw = path.read_bytes()
    try:
        s = raw.decode("utf-8")
    except UnicodeDecodeError:
        issues.append("invalid UTF-8")
        s = raw.decode("utf-8", "replace")
    title_m = TITLE_RE.search(s)
    title = html.unescape(strip_html(title_m.group(1))) if title_m else ""
    canon_m = CANON_RE.search(s)
    canon = html.unescape((canon_m.group(1) or canon_m.group(2) or "")) if canon_m else ""
    desc_m = DESC_RE.search(s)
    desc = html.unescape((desc_m.group(1) or desc_m.group(2) or "")) if desc_m else ""
    if not title:
        issues.append("missing title")
    if not canon:
        issues.append("missing canonical")
    if canon and (urllib.parse.urlsplit(canon).path.rstrip("/") or "/") != (url.rstrip("/") or "/"):
        issues.append(f"canonical mismatch {canon} != {url}")
    if not desc:
        issues.append("missing description")
    h1n = len(H1_RE.findall(s))
    if h1n != 1:
        issues.append(f"h1 count {h1n}")
    if not LANG_RE.search(s):
        issues.append("missing html lang")
    if not VIEW_RE.search(s):
        issues.append("missing viewport")
    if "$[" in s or "@input(" in s or "@content" in s:
        issues.append("unresolved Nift syntax")
    img_tags = len(IMG_RE.findall(s))
    if img_tags:
        issues.append("img tag present (expected placeholders only)")
    if REMOTE_IMG_RE.search(s):
        issues.append("remote img src present")
    raw_checked = False
    # Content marker checks against prepared context
    ctx_path = root / "generated/data/routes" / (name + ".json")
    ctx = None
    if ctx_path.exists():
        try:
            ctx = json.loads(ctx_path.read_text())
        except Exception:
            issues.append("invalid context JSON")
    if ctx:
        if ctx.get("title") and strip_html(ctx["title"]) not in html.unescape(strip_html(s)):
            # Titles may be HTML-escaped differently; compare unescaped visible text.
            if strip_html(ctx["title"]) not in s and html.escape(ctx["title"]) not in s:
                issues.append("missing context title")
        md = ctx.get("meta_description") or ""
        if md and strip_html(md)[:60] not in html.unescape(strip_html(desc)):
            # meta description may be truncated/modified only intentionally; flag
            issues.append("meta description differs from context")
        fid = ctx.get("id")
        if fam == "artworks" and fid:
            ref = ctx.get("main_reference_number") or ""
            if ref and ref not in html.unescape(strip_html(s)):
                issues.append("missing artwork reference number")
            if ctx.get("has_description"):
                plain = strip_html(ctx.get("description_html") or "")
                if plain and plain[:50] not in html.unescape(strip_html(s)):
                    issues.append("missing artwork description text")
            art = ctx.get("artists") or []
            plain_all = html.unescape(strip_html(s))
            if art and strip_html(art[0].get("title", "")) not in plain_all:
                issues.append("missing artist name")
            for row in ctx.get("tombstone_rows") or []:
                key = strip_html(row.get("key", ""))
                if key and key not in plain_all:
                    issues.append(f"missing tombstone key {row.get('key')}")
                    break
        if fam in ("article", "highlight", "press_release", "printed_publication", "educator_resource", "generic_page", "digital_publication", "legal"):
            if ctx.get("has_body"):
                plain = strip_html(ctx.get("body_html") or "")
                if plain and plain[:45] not in html.unescape(strip_html(s)):
                    issues.append("missing body text")
        if fam in ("artist", "gallery", "department"):
            arts = ctx.get("artworks") or []
            if arts and strip_html(arts[0].get("title", "")) not in html.unescape(strip_html(s)):
                issues.append("missing first related artwork title")
        if "items" in ctx and ctx.get("items"):
            it = ctx["items"][0]
            if it.get("title") and strip_html(it["title"]) not in html.unescape(strip_html(s)):
                issues.append("missing first listing item title")
            if it.get("url") and it["url"] not in s:
                issues.append("missing first listing item link")
        raw_checked = check_raw_fields(root, fam, ctx, html.unescape(strip_html(s)), issues)
    meta = {"name": name, "url": url, "family": fam, "title": title, "canonical": canon, "description": desc, "size": len(raw), "issues": issues, "missing": False, "img_tags": img_tags, "raw_checked": raw_checked}
    return meta


def check_indexes_and_redirects(root, routes, redirects, rewrites):
    issues = []
    route_urls = {(r["url"].rstrip("/") or "/") for r in routes}
    route_names = {r["name"] for r in routes}
    public = root / "public"
    # rewrites: source is long canonical URL, target is /stored-name (short tracked name)
    for src, dst in rewrites.items():
        if (src.rstrip("/") or "/") not in route_urls:
            issues.append(f"rewrite source not a canonical route: {src[:80]}")
            break
    for src, dst in rewrites.items():
        if dst.lstrip("/") not in route_names:
            issues.append(f"rewrite target not a tracked name: {dst[:80]}")
            break
    for r in redirects:
        to = urllib.parse.urlsplit(r["to"]).path
        if (urllib.parse.unquote(to).rstrip("/") or "/") not in route_urls:
            issues.append(f"redirect target not a canonical route: {r['to'][:80]}")
            break
    rp = public / "_redirects"
    redirect_rules = 0
    if not rp.exists():
        issues.append("public/_redirects missing")
    else:
        lines = [ln for ln in rp.read_text().splitlines() if ln.strip() and not ln.lstrip().startswith("#")]
        redirect_rules = len(lines)
        if len(lines) != len(redirects) + len(rewrites):
            issues.append(f"_redirects rule count {len(lines)} != redirects+rewrites {len(redirects) + len(rewrites)}")
        expected_r = {(r["from"], r["to"], "301") for r in redirects}
        expected_w = {(k, v, "200") for k, v in rewrites.items()}
        got = set()
        for ln in lines:
            parts = ln.rsplit(" ", 2)
            if len(parts) == 3:
                got.add((parts[0], parts[1], parts[2]))
        if expected_r - got:
            issues.append(f"_redirects missing {len(expected_r - got)} redirect rules")
        if expected_w - got:
            issues.append(f"_redirects missing {len(expected_w - got)} rewrite rules")
    index_dir = public / "search-data"
    expected_index_counts = {
        "artworks": 140127, "artists": 15317, "exhibitions": 6267, "events": 2941,
        "articles": 590, "educator": 68, "highlights": 52, "pages": 217, "press": 400,
        "publications": 272,
    }
    index_counts = {}
    for name, expected in expected_index_counts.items():
        p = index_dir / f"{name}.json"
        if not p.exists():
            issues.append(f"search index missing: {name}.json")
            continue
        try:
            doc = json.loads(p.read_text())
        except Exception:
            issues.append(f"search index invalid JSON: {name}.json")
            continue
        if isinstance(doc, dict) and "f" in doc and "r" in doc:
            fields = doc["f"]
            rows = doc["r"]
            if "url" not in fields:
                issues.append(f"search index {name}.json missing url field")
                urls = []
            else:
                ui = fields.index("url")
                urls = [row[ui] if isinstance(row, list) and ui < len(row) else None for row in rows]
        elif isinstance(doc, list):
            rows = doc
            urls = [row.get("url") if isinstance(row, dict) else None for row in doc]
        else:
            issues.append(f"search index {name}.json unexpected structure")
            continue
        if len(rows) != expected:
            issues.append(f"search index {name}.json count {len(rows)} != {expected}")
        if any((u or "").rstrip("/") not in route_urls and "/" + (u or "") not in route_names for u in urls[:5000]):
            issues.append(f"search index {name}.json contains non-route URL")
        index_counts[name] = len(rows)
    return {
        "redirect_rules": redirect_rules,
        "search_index_counts": index_counts,
        "issues": issues,
    }



def link_check(meta, root, route_set, redirect_set, rewrite_set):
    # Links are extracted separately over stored HTML for pages flagged in a sample/all pass.
    return []


def verify(root: Path, compare: Path | None, sample: int | None, workers: int):
    t0 = time.perf_counter()
    root = root.resolve()
    routes, redirects, rewrites = load_maps(root)
    if sample:
        step = max(1, len(routes) // sample)
        subset = routes[::step]
    else:
        subset = routes
    nworkers = workers or min(20, os.cpu_count() or 4)
    results = []
    with concurrent.futures.ProcessPoolExecutor(max_workers=nworkers) as ex:
        for m in ex.map(check_worker, [(str(root), r) for r in subset], chunksize=100):
            results.append(m)
    issue_counter = Counter()
    for m in results:
        for i in m["issues"]:
            key = i.split(" ")[0] if i.startswith("missing tombstone") is False else "missing tombstone key"
            issue_counter[i if not i.startswith("missing tombstone key") else "missing tombstone key"] += 1
    missing = sum(1 for m in results if m["missing"])
    families = Counter(m["family"] for m in results)
    total_size = sum(m["size"] for m in results)
    raw_checked = sum(1 for m in results if m.get("raw_checked"))
    img_tags = sum(m.get("img_tags", 0) for m in results)
    structural = check_indexes_and_redirects(root, routes, redirects, rewrites)

    # Link checks on representative sample (stride across all routes) to keep work bounded.
    aset = {(r["url"].rstrip("/") or "/") for r in routes}
    rset = {(r["from"].rstrip("/") or "/") for r in redirects}
    wset = set(rewrites.keys())
    sample_routes = routes[::max(1, len(routes) // 1200)] if not sample else subset[:200]
    broken = Counter()
    broken_fams = {}
    total_links = 0
    for r in sample_routes:
        p = root / "public" / (r["name"] + ".html")
        if not p.exists():
            continue
        s = p.read_text(errors="ignore")
        base = "http://local" + r["url"]
        for raw in LINK_RE.findall(s):
            if raw.startswith(("http://", "https://", "mailto:", "tel:", "data:", "javascript:", "#")):
                continue
            total_links += 1
            path = urllib.parse.urlsplit(urllib.parse.urljoin(base, raw)).path
            key = urllib.parse.unquote(path).rstrip("/") or "/"
            if key in aset or key in rset or key in wset:
                continue
            fp = root / "public" / path.lstrip("/")
            if fp.is_file():
                continue
            broken[key] += 1
            broken_fams.setdefault(key, set()).add(r["family"])
    report = {
        "repository": root.name,
        "verified_routes": len(results),
        "total_routes": len(routes),
        "missing_pages": missing,
        "total_html_bytes_sampled": total_size,
        "average_html_bytes": round(total_size / max(1, len(results)), 1),
        "families": dict(families),
        "issue_counts": dict(issue_counter),
        "pages_with_issues": sum(1 for m in results if m["issues"]),
        "issue_examples": [{"name": m["name"], "issues": m["issues"]} for m in results if m["issues"]][:20],
        "raw_dataset_checked_pages": raw_checked,
        "img_tags_in_output": img_tags,
        "external_img_tags_in_output": sum(1 for m in results if any(i == "remote img src present" for i in m["issues"])),
        "index_and_redirect_issues": structural["issues"],
        "index_and_redirect_checks": {
            "redirect_rules": structural["redirect_rules"],
            "search_index_counts": structural["search_index_counts"],
        },
        "link_sample_pages": len(sample_routes),
        "link_sample_total_links": total_links,
        "broken_internal_links_unique": len(broken),
        "broken_internal_links_top": [
            {"target": k, "occurrences": v, "families": sorted(broken_fams[k])} for k, v in broken.most_common(30)
        ],
        "redirects": len(redirects),
        "rewrites": len(rewrites),
        "nift_version_expected": "4.15.0",
        "seconds": round(time.perf_counter() - t0, 2),
    }
    if compare:
        croot = compare.resolve()
        croutes, credirects, crewrites = load_maps(croot)
        report["comparison"] = {
            "route_sets_equal": {(r["url"], r["family"]) for r in routes} == {(r["url"], r["family"]) for r in croutes},
            "tracked_name_sets_equal": {r["name"] for r in routes} == {r["name"] for r in croutes},
            "route_count": len(routes),
            "compare_route_count": len(croutes),
            "redirects_equal": sorted(redirects, key=lambda x: x["from"]) == sorted(credirects, key=lambda x: x["from"]),
            "rewrites_equal": rewrites == crewrites,
            "route_only_here": len({(r["url"], r["family"]) for r in routes} - {(r["url"], r["family"]) for r in croutes}),
            "route_only_compare": len({(r["url"], r["family"]) for r in croutes} - {(r["url"], r["family"]) for r in routes}),
        }
        # Compare metadata across all routes when not sampled; otherwise sampled subset.
        csubset = {r["name"]: r for r in croutes}
        to_check = subset if sample else routes
        mismatches = Counter()
        examples = []
        with concurrent.futures.ProcessPoolExecutor(max_workers=nworkers) as ex:
            cms = list(ex.map(check_worker, [(str(croot), csubset[r["name"]]) for r in to_check if r["name"] in csubset], chunksize=100))
        cmap = {m["name"]: m for m in cms}
        for m in results:
            other = cmap.get(m["name"])
            if not other:
                mismatches["missing compare page"] += 1
                continue
            for field in ("title", "canonical", "description"):
                if m[field] != other[field]:
                    mismatches[field] += 1
                    if len(examples) < 15:
                        examples.append({"name": m["name"], "field": field, "a": m[field][:160], "b": other[field][:160]})
        report["comparison"]["metadata_checked"] = len(results)
        report["comparison"]["metadata_mismatches"] = dict(mismatches)
        report["comparison"]["metadata_mismatch_examples"] = examples
    return report


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--compare", default=None)
    ap.add_argument("--sample", type=int, default=None, help="verify a stride sample of N routes")
    ap.add_argument("--workers", type=int, default=0)
    ap.add_argument("--out", default=None)
    args = ap.parse_args()
    rep = verify(ROOT, Path(args.compare) if args.compare else None, args.sample, args.workers)
    if args.out:
        Path(args.out).write_text(json.dumps(rep, indent=2) + "\n")
    print(json.dumps(rep, indent=2))
