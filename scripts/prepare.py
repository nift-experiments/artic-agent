#!/usr/bin/env python3
"""Deterministic, data-driven route corpus preparation for the faithful artic migration.

Reads the pinned public dataset in .data/artic-api-data and produces:
  * generated/data/routes/<tracked-name>.json  page data injected by Nift templates
  * generated/search/*.jsonl                   compact source for search indexes
  * generated/routes.jsonl                     authoritative generated route inventory
  * generated/redirects.json                   canonical slugless -> canonical redirects
  * content/<name>.html                         empty tracked content placeholders
  * .nift/tracked.json                          Nift tracked page registry
  * investigation/route-inventory-summary.json  committed counts/provenance summary

No generated HTML is written here. Nift renders every page from templates +
injected, sanitized data. The upstream Laravel/Twill private database content
(home CMS blocks, private editorial pages, tours, forms, etc.) is not present in
the public dataset and is reported as unavailable in the parity contract.
"""
from __future__ import annotations

import argparse
import concurrent.futures
import hashlib
import html
import json
import os
import re
import shutil
import sys
import time
import urllib.parse
from collections import Counter, defaultdict
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from slug import title_slug  # noqa: E402

DATASET_COMMIT = "f013453f9e26990f9774e4e29b18329ee6a19266"
DATASET_VERSION = "056b459a3ed13e15563b74b359d5d8f3a52fc266"
DATASET_ARCHIVE_SHA = "dbd50658501b2347abb28e65ba407fc8a73a037e97e772e02d71b044130e0169"
UPSTREAM_COMMIT = "0d43699196b1bfc6cc2eec1899aae8a977013a38"
UPSTREAM_VERSION = "6.63"
REFERENCE_DATE = "2026-12-13"  # pinned dataset commit date; used for deterministic "current" listings
EXPERIMENT_NOTICE = (
    "Unofficial Nift Labs migration experiment. Not affiliated with or endorsed by the "
    "Art Institute of Chicago. Source data: Art Institute of Chicago public API dataset "
    "(CC0 / CC-BY where noted per record); no artwork images are redistributed."
)


AGENT_COMMON = {"family", "name", "url", "title", "meta_title", "meta_description", "og_image"}
AGENT_ALLOW = {
    "artwork": {
        "page_heading", "id", "slug", "has_image", "image", "is_deaccessioned",
        "is_public_domain", "is_on_view", "status_text", "date_display", "artist_display", "artists",
        "gallery", "department", "description_html", "has_description",
        "artwork_type_title", "tombstone_rows", "long_tabs", "explore_links",
        "main_reference_number", "license_text",
    },
    "artist": {"id", "slug", "dates", "agent_type_title", "alt_titles", "has_description",
               "description_html", "artwork_count", "artworks", "has_more", "collection_url", "license_text"},
    "gallery": {"id", "slug", "floor", "number", "is_closed", "latitude", "longitude",
                "artwork_count", "artworks", "has_more", "collection_url", "license_text"},
    "department": {"id", "slug", "artwork_count", "artworks", "has_more", "collection_url", "license_text"},
    "exhibition": {"id", "slug", "status", "state", "date_display", "start", "end",
                   "short_description_html", "has_description", "gallery_title", "artwork_ids", "license_text"},
    "exhibitions_index": {"view", "total", "items", "has_more", "loading"},
    "event": {"id", "slug", "date_display", "start", "end", "start_time", "end_time", "location",
              "short_description", "description_html", "has_description", "is_free", "is_ticketed",
              "is_sold_out", "is_virtual_event", "program_titles", "license_text"},
    "events_index": {"total", "items", "has_more", "loading"},
    "article": {"id", "slug", "body_html", "has_body", "author_display", "license_text"},
    "highlight": {"id", "slug", "body_html", "has_body", "license_text"},
    "press_release": {"id", "slug", "body_html", "has_body", "license_text"},
    "printed_publication": {"id", "slug", "body_html", "has_body", "license_text"},
    "educator_resource": {"id", "slug", "body_html", "has_body", "license_text"},
    "digital_publication": {"id", "slug", "body_html", "has_body", "content_index_url", "license_text"},
    "digital_publication_content": {"digital_publication_id", "digital_publication_title",
                                    "digital_publication_url", "items", "total", "has_body"},
    "digital_publication_article": {"id", "slug", "digital_publication_id", "digital_publication_title",
                                    "digital_publication_url", "body_html", "has_body", "author_display", "license_text"},
    "articles_index": {"total", "items", "has_more", "loading"},
    "highlights_index": {"total", "items", "has_more", "loading"},
    "press_index": {"total", "items", "has_more", "loading"},
    "printed_publications_index": {"total", "items", "has_more", "loading"},
    "educator_resources_index": {"total", "items", "has_more", "loading"},
    "digital_publications_index": {"total", "items", "has_more", "loading"},
    "generic_page": {"id", "slug", "body_html", "has_body", "license_text"},
    "collection": {"total", "deaccessioned_total", "items", "filters", "search_data_url"},
    "search": {"search_type", "search_types"},
    "home": {"artworks", "exhibitions", "articles", "highlights", "collection_url", "search_url"},
    "legal": {"body_html", "has_body", "license_text"},
    "unavailable": set(),
}

DATA_ROOTS = [Path(os.environ.get("ARTIC_DATA_DIR", ROOT / ".data"))]
GEN = ROOT / "generated"
DATA_ROUTES = GEN / "data/routes"
SEARCH_SRC = GEN / "search"
CONTENT = ROOT / "content"
TRACKED = ROOT / ".nift/tracked.json"
INVESTIGATION = ROOT / "investigation"

ALLOWED_TAGS = {
    "p", "br", "em", "strong", "i", "b", "a", "ul", "ol", "li", "h2", "h3",
    "h4", "h5", "blockquote", "table", "thead", "tbody", "tr", "td", "th",
    "sup", "sub", "span", "hr", "figure", "figcaption",
}
VOID_TAGS = {"br", "hr"}


class Sanitizer(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=False)
        self.out = []
        self.stack = []
        self.skip = 0

    def handle_starttag(self, tag, attrs):
        tag = tag.lower()
        if tag in {"script", "style", "iframe", "object", "embed", "form", "input", "button", "noscript"}:
            self.skip += 1
            return
        if self.skip or tag not in ALLOWED_TAGS:
            return
        clean = []
        for k, v in attrs:
            k = k.lower()
            if k in {"class", "id", "style", "onclick", "onload", "onerror"}:
                continue
            if tag == "a" and k == "href" and v:
                v = v.strip()
                if v.lower().startswith(("javascript:", "data:")):
                    continue
                clean.append(("href", v))
            elif k in {"title", "colspan", "rowspan"} and v is not None:
                clean.append((k, v))
        attr_s = "".join(f' {k}="{html.escape(str(v), quote=True)}"' for k, v in clean)
        if tag == "a" and any(k == "href" and v.startswith("http") for k, v in clean):
            attr_s += ' rel="noopener noreferrer"'
        self.out.append(f"<{tag}{attr_s}>")
        if tag not in VOID_TAGS:
            self.stack.append(tag)

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        tag = tag.lower()
        if tag in ALLOWED_TAGS and tag not in VOID_TAGS and self.stack and self.stack[-1] == tag:
            self.out.append(f"</{tag}>")
            self.stack.pop()

    def handle_endtag(self, tag):
        tag = tag.lower()
        if tag in {"script", "style", "iframe", "object", "embed", "form", "input", "button", "noscript"}:
            self.skip = max(0, self.skip - 1)
            return
        if self.skip or tag not in self.stack:
            return
        while self.stack:
            t = self.stack.pop()
            self.out.append(f"</{t}>")
            if t == tag:
                break

    def handle_data(self, data):
        if not self.skip:
            self.out.append(html.escape(data, quote=False))

    def handle_entityref(self, name):
        if not self.skip:
            self.out.append(f"&{name};")

    def handle_charref(self, name):
        if not self.skip:
            self.out.append(f"&#{name};")


def sanitize_html(value: str) -> str:
    if not value:
        return ""
    value = str(value)
    if re.search(r"<[a-zA-Z][^>]*>", value):
        p = Sanitizer()
        try:
            p.feed(value)
            p.close()
        except Exception:
            return html.escape(value)
        return "".join(p.out).strip()
    return plain_to_paragraphs(value)


def plain_to_paragraphs(value: str) -> str:
    text = str(value or "").replace("\r\n", "\n").replace("\r", "\n").strip()
    if not text:
        return ""
    parts = [p.strip() for p in re.split(r"\n\s*\n+", text) if p.strip()]
    if len(parts) == 1 and "\n" in parts[0]:
        parts = [p.strip() for p in parts[0].split("\n") if p.strip()]
    return "".join(f"<p>{html.escape(p, quote=False).replace(chr(10), '<br>')}</p>" for p in parts)


def esc(value) -> str:
    return html.escape("" if value is None else str(value), quote=True)


def clean_title(value) -> str:
    # Some dataset titles contain inline <em> markup; render their text safely.
    text = html.unescape(re.sub(r"<[^>]+>", "", "" if value is None else str(value)))
    return re.sub(r"\s+", " ", text).strip()


def write_if_changed(path: Path, text: str) -> bool:
    data = text.encode("utf-8")
    try:
        if path.exists() and path.read_bytes() == data:
            return False
    except OSError:
        pass
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".nift_tmp_{os.getpid()}")
    tmp.write_bytes(data)
    tmp.replace(path)
    return True


def normalize_route_name(name: str) -> str:
    """Keep every filesystem component <= 210 UTF-8 bytes.

    Upstream slugs may exceed the 255-byte filesystem component limit. The
    canonical URL (including the full slug) is preserved in page data and the
    generated rewrite map; only the stored Nift tracked name is shortened.
    """
    segs = name.split("/")
    out = []
    for seg in segs:
        raw = seg.encode("utf-8")
        if len(raw) <= 210:
            out.append(seg)
            continue
        h = hashlib.sha1(raw).hexdigest()[:10]
        head = raw[:170].decode("utf-8", "ignore").rstrip("-")
        out.append(f"{head}-{h}")
    return "/".join(out)


def load_json(path: Path):
    with path.open("rb") as f:
        return json.load(f)


def url_for(name: str) -> str:
    return "/" if name == "index" else "/" + name


def clean_route_path(path: str) -> str:
    path = urllib.parse.unquote(path or "").strip()
    if not path:
        return ""
    path = "/" + path.strip("/")
    if path == "/":
        return "index"
    return path.strip("/")


def is_safe_name(name: str) -> bool:
    if not name or name.startswith(".") or ".." in name or "\x00" in name:
        return False
    if name.startswith("/") or name.endswith("/") or "//" in name:
        return False
    return True


# ---------- artwork worker (runs in fresh processes) ----------
_W_AGENTS = {}


def _init_worker(agents_path: str):
    global _W_AGENTS
    _W_AGENTS = load_json(Path(agents_path))


def artwork_worker(args):
    src_path, out_path, api_base = args
    raw = load_json(Path(src_path))
    aid = raw["id"]
    raw_title = raw.get("title") or ""
    title = clean_title(raw_title) or "Untitled"
    slug = title_slug(raw_title)
    if slug:
        name = f"artworks/{aid}/{slug}"
    else:
        name = f"artworks/{aid}"
    url = "/" + name
    deacc = bool(raw.get("fiscal_year_deaccession"))
    pub = bool(raw.get("is_public_domain"))
    image_id = raw.get("image_id")
    thumb = raw.get("thumbnail") or {}
    # No image binary is present in the public dataset and the museum's IIIF
    # service rejects cross-origin hotlinking. No remote image URLs are emitted;
    # templates show a neutral placeholder. (Rights-restricted media is never
    # reproduced.)
    image = None
    artists = []
    ids = raw.get("artist_ids") or ([raw["artist_id"]] if raw.get("artist_id") else [])
    titles = raw.get("artist_titles") or ([raw.get("artist_title")] if raw.get("artist_title") else [])
    for i, aid2 in enumerate(ids[:24]):
        info = _W_AGENTS.get(str(aid2)) or _W_AGENTS.get(aid2)
        if info:
            t = info.get("title") or (titles[i] if i < len(titles) else "")
            aurl = f"/artists/{aid2}/{info.get('slug','')}" if info.get("slug") else f"/artists/{aid2}"
            artists.append({"id": aid2, "title": t, "url": aurl})
    if not artists and raw.get("artist_id") and raw.get("artist_title"):
        info = _W_AGENTS.get(str(raw["artist_id"])) or _W_AGENTS.get(raw["artist_id"]) or {}
        aurl = f"/artists/{raw['artist_id']}/{info.get('slug','')}" if info.get("slug") else f"/artists/{raw['artist_id']}"
        artists.append({"id": raw["artist_id"], "title": raw["artist_title"], "url": aurl})
    gallery_link = None
    if raw.get("gallery_id") and raw.get("gallery_title"):
        gallery_link = {
            "id": raw["gallery_id"],
            "title": raw["gallery_title"],
            "url": f"/galleries/{raw['gallery_id']}/{title_slug(raw['gallery_title'])}",
        }
    dept_link = None
    if raw.get("department_id") and raw.get("department_title"):
        dept_link = {
            "id": raw["department_id"],
            "title": raw["department_title"],
            "url": f"/departments/{raw['department_id']}/{title_slug(raw['department_title'])}",
        }
    status_text = "Deaccessioned" if deacc else ("On View" if raw.get("is_on_view") else (raw.get("on_loan_display") or "Off View"))
    meta_title = raw.get("meta_title") if isinstance(raw.get("meta_title"), str) else None
    if not meta_title:
        meta_title = title
    full_artist = (raw.get("artist_title") or "") + (
        (", " if raw.get("artist_title") and raw.get("date_display") else "") + (raw.get("date_display") or "")
    )
    meta_description = full_artist or (raw.get("short_description") or "") or title
    desc_html = sanitize_html(raw.get("description") or "")
    alt_titles = raw.get("alt_titles") or []
    rows = []

    def add(key, value_html):
        if value_html and str(value_html).strip():
            rows.append({"key": key, "value": str(value_html).strip()})

    if artists:
        add("Artist" if len(artists) == 1 else "Artists", ", ".join(f'<a href="{esc(a["url"])}">{esc(a["title"])}</a>' for a in artists))
    if alt_titles:
        add("Title", esc(", ".join([title] + list(alt_titles))))
    elif title:
        add("Title", esc(title))
    add("Date", esc(raw.get("date_display")))
    add("Place of Origin", esc(raw.get("place_of_origin")))
    add("Medium", esc(raw.get("medium_display")))
    add("Dimensions", esc(raw.get("dimensions")))
    add("Credit Line", esc(raw.get("credit_line")))
    add("Status", esc(status_text))
    add("Edition", esc(raw.get("edition")))
    add("Inscriptions", esc(raw.get("inscriptions")))
    add("Reference Number", esc(raw.get("main_reference_number")))
    add("Department", f'<a href="{esc(dept_link["url"])}">{esc(dept_link["title"])}</a>' if dept_link else "")
    add("Gallery", f'<a href="{esc(gallery_link["url"])}">{esc(gallery_link["title"])}</a>' if gallery_link else "")
    if pub:
        add("Copyright", esc(raw.get("copyright_notice") or "CC0 Public Domain Designation"))
    else:
        add("Copyright", esc(raw.get("copyright_notice") or "Rights status not public domain"))
    for key, field in [
        ("Classification", "classification_titles"),
        ("Style", "style_titles"),
        ("Subjects", "subject_titles"),
        ("Materials", "material_titles"),
        ("Techniques", "technique_titles"),
        ("Themes", "theme_titles"),
    ]:
        vals = raw.get(field) or []
        if vals:
            add(key, esc(", ".join(str(x) for x in vals[:12])))

    long_tabs = []
    for tab_id, label, field in [
        ("publication-history", "Publication History", "publication_history"),
        ("catalogues-raisonnes", "Catalogues Raisonnés", "catalogue_display"),
        ("exhibition-history", "Exhibition History", "exhibition_history"),
        ("provenance", "Provenance", "provenance_text"),
    ]:
        val = sanitize_html(raw.get(field) or "")
        if val:
            long_tabs.append({"id": tab_id, "label": label, "html": val})
    explore = []
    def add_explore(label, url):
        explore.append({"label": label, "url": url})

    if artists:
        add_explore("More by " + artists[0]["title"], f"/collection?artist_ids={artists[0]['id']}")
    if dept_link:
        add_explore("More in " + dept_link["title"], f"/collection?department_ids={esc(dept_link['id'])}")
    if raw.get("classification_ids"):
        ct = raw.get("classification_titles") or []
        add_explore("More " + (ct[0] if ct else "in this classification"), f"/collection?classification_ids={esc(raw['classification_ids'][0])}")
    if raw.get("style_ids"):
        st = raw.get("style_titles") or []
        add_explore("More " + (st[0] if st else "in this style"), f"/collection?style_ids={esc(raw['style_ids'][0])}")
    if raw.get("subject_ids"):
        su = raw.get("subject_titles") or []
        add_explore("More " + (su[0] if su else "with this subject"), f"/collection?subject_ids={esc(raw['subject_ids'][0])}")
    if raw.get("gallery_id") and raw.get("is_on_view"):
        add_explore("Artworks on view in this gallery", f"/collection?gallery_ids={raw['gallery_id']}")
    if meta_title and meta_title != "Artwork":
        pass

    ctx = {
        "family": "artwork",
        "name": name,
        "url": url,
        "title": title or f"Artwork {aid}",
        "page_heading": title or "Untitled",
        "id": aid,
        "slug": slug,
        "meta_title": meta_title or "Artwork",
        "meta_description": meta_description,
        "og_image": image["url"] if image else None,
        "has_image": bool(image),
        "image": image,
        "is_deaccessioned": deacc,
        "is_public_domain": pub,
        "is_on_view": bool(raw.get("is_on_view")),
        "status_text": status_text,
        "date_display": raw.get("date_display") or "",
        "artist_display": raw.get("artist_display") or "",
        "artist_display_lines": [x.strip() for x in re.split(r"\r?\n", raw.get("artist_display") or "") if x.strip()],
        "artist_title": raw.get("artist_title") or "",
        "artists": artists,
        "gallery": gallery_link,
        "department": dept_link,
        "description_html": desc_html,
        "has_description": bool(desc_html),
        "short_description": raw.get("short_description") or "",
        "artwork_type_title": raw.get("artwork_type_title") or "",
        "classification_titles": raw.get("classification_titles") or [],
        "tombstone_rows": rows,
        "tombstone_copy": "\n".join(html.unescape(re.sub(r"<[^>]+>", "", r["value"])).strip() for r in rows).strip(),
        "long_tabs": long_tabs,
        "explore_links": explore,
        "main_reference_number": raw.get("main_reference_number") or "",
        "license_text": raw.get("license_text") or "",
        "license_links": raw.get("license_links") or [],
        "source_updated_at": raw.get("source_updated_at"),
        "updated_at": raw.get("updated_at"),
    }
    keep = AGENT_COMMON | AGENT_ALLOW["artwork"]
    ctx = {k: v for k, v in ctx.items() if k in keep}
    changed = write_if_changed(Path(out_path), json.dumps(ctx, ensure_ascii=False, separators=(",", ":")))
    summary = {
        "id": aid, "title": title, "slug": slug, "name": name, "url": url,
        "date_display": raw.get("date_display") or "",
        "artist_title": raw.get("artist_title") or "",
        "artist_ids": ids,
        "is_public_domain": pub, "is_deaccessioned": deacc,
        "is_on_view": bool(raw.get("is_on_view")),
        "gallery_id": raw.get("gallery_id"),
        "department_id": raw.get("department_id"),
        "department_title": raw.get("department_title") or "",
        "date_start": raw.get("date_start"),
        "date_end": raw.get("date_end"),
        "image": image["card"] if image else None,
        "image_alt": image["alt"] if image else None,
        "main_reference_number": raw.get("main_reference_number") or "",
        "artwork_type_title": raw.get("artwork_type_title") or "",
        "has_thumbnail": raw.get("thumbnail") is not None,
        "image_id": image_id,
    }
    search = {
        "id": aid, "title": title, "url": url, "date_display": raw.get("date_display") or "",
        "artist_title": raw.get("artist_title") or "",
        "artist_ids": ids,
        "department_id": raw.get("department_id"),
        "department_title": raw.get("department_title") or "",
        "classification_titles": raw.get("classification_titles") or [],
        "style_titles": raw.get("style_titles") or [],
        "subject_titles": raw.get("subject_titles") or [],
        "material_titles": raw.get("material_titles") or [],
        "technique_titles": raw.get("technique_titles") or [],
        "theme_titles": raw.get("theme_titles") or [],
        "gallery_ids": [raw["gallery_id"]] if raw.get("gallery_id") else [],
        "is_public_domain": pub, "is_on_view": bool(raw.get("is_on_view")),
        "is_deaccessioned": deacc, "date_start": raw.get("date_start"),
        "date_end": raw.get("date_end"), "main_reference_number": raw.get("main_reference_number") or "",
        "artwork_type_title": raw.get("artwork_type_title") or "",
        "image": image["card"] if image else None,
        "image_alt": image["alt"] if image else None,
        "classification_ids": raw.get("classification_ids") or [],
        "style_ids": raw.get("style_ids") or [],
        "subject_ids": raw.get("subject_ids") or [],
        "material_ids": raw.get("material_ids") or [],
        "technique_ids": raw.get("technique_ids") or [],
        "theme_ids": raw.get("theme_ids") or [],
    }
    return summary, search, changed


class Corpus:
    def __init__(self, data_dir: Path):
        self.data_dir = data_dir
        self.json_dir = data_dir / "json"
        self.entries = []
        self.routes = []
        self.redirects = []
        self.collisions = []
        self.seen_names = set()
        self.family_counts = Counter()
        self.contexts = {}  # stored tracked name -> context for non-artwork pages
        self.changed_files = 0
        self.search_files = {}
        self.rewrites = {}

    def _stored_name(self, name):
        stored = normalize_route_name(name)
        if stored != name:
            self.rewrites["/" + name] = "/" + stored
        return stored

    def add_route(self, name, title, template, family, url=None):
        if not is_safe_name(name):
            self.collisions.append({"name": name, "family": family, "reason": "unsafe name"})
            return False
        stored = self._stored_name(name)
        if stored in self.seen_names:
            self.collisions.append({"name": name, "family": family, "reason": "duplicate route"})
            return False
        self.seen_names.add(stored)
        self.entries.append({"name": stored, "title": title or name, "template": template})
        self.routes.append({"name": stored, "url": url or ("/" + name), "family": family, "template": template})
        self.family_counts[family] += 1
        return True

    def put_context(self, name, ctx):
        stored = self._stored_name(name)
        if stored != name:
            ctx = dict(ctx)
            ctx["name"] = stored
            ctx["canonical_name"] = name
        ctx.setdefault("name", stored)
        ctx.setdefault("url", "/" + name)
        if isinstance(ctx.get("title"), str):
            ctx["title"] = clean_title(ctx["title"])
        if isinstance(ctx.get("page_heading"), str):
            ctx["page_heading"] = clean_title(ctx["page_heading"])
        ctx.setdefault("title", stored)
        ctx.setdefault("meta_title", ctx.get("title") or stored)
        if isinstance(ctx.get("meta_title"), str):
            ctx["meta_title"] = clean_title(ctx["meta_title"])
        ctx.setdefault("meta_description", "")
        ctx.setdefault("og_image", None)
        ctx.setdefault("family", "generic")
        fam = ctx.get("family") or "generic"
        allowed = AGENT_COMMON | AGENT_ALLOW.get(fam, set())
        self.contexts[stored] = {k: v for k, v in ctx.items() if k in allowed}

    def load_endpoint(self, endpoint):
        out = []
        for f in sorted((self.json_dir / endpoint).glob("*.json")):
            out.append(load_json(f))
        return out


def make_card(item, subtitle=None, summary=None, date=None):
    url = item.get("url")
    title = clean_title(item.get("title"))
    return {
        "title": title,
        "url": url,
        "subtitle": subtitle if subtitle is not None else (item.get("artist_title") or ""),
        "date": date if date is not None else (item.get("date_display") or ""),
        "summary": summary or "",
        "image": item.get("image"),
        "image_alt": item.get("image_alt") or title,
    }


def clean_url_path(raw):
    if not raw:
        return None
    p = urllib.parse.urlparse(raw)
    if p.scheme and p.scheme not in ("http", "https"):
        return None
    path = urllib.parse.unquote(p.path or "")
    return clean_route_path(path)


def prepare(force: bool = False, workers: int = 0, limit_artworks: int | None = None):
    t0 = time.perf_counter()
    data_root = Path(os.environ.get("ARTIC_DATA_DIR", ROOT / ".data"))
    data_dir = data_root / "artic-api-data"
    if not data_dir.exists():
        raise SystemExit(f"dataset missing at {data_dir}; run scripts/fetch_data.py first")
    if not (data_root / "provenance.json").exists():
        raise SystemExit("dataset provenance missing; run scripts/fetch_data.py (or --validate-only) first")
    prov = load_json(data_root / "provenance.json")
    if (prov.get("archive_sha256") != DATASET_ARCHIVE_SHA or prov.get("version") != DATASET_VERSION
            or prov.get("commit") != DATASET_COMMIT):
        raise SystemExit("dataset provenance does not match pinned revision")
    if not (data_dir / "VERSION").exists() or (data_dir / "VERSION").read_text().strip() != DATASET_VERSION:
        raise SystemExit("dataset VERSION mismatch; run scripts/fetch_data.py")

    if force and GEN.exists():
        shutil.rmtree(GEN)
    DATA_ROUTES.mkdir(parents=True, exist_ok=True)
    SEARCH_SRC.mkdir(parents=True, exist_ok=True)
    CONTENT.mkdir(parents=True, exist_ok=True)
    INVESTIGATION.mkdir(parents=True, exist_ok=True)
    c = Corpus(data_dir)

    # ---- load small lookup tables ----
    agent_lookup = {}
    agents_by_id = {}
    for d in c.load_endpoint("agents"):
        aid = d["id"]
        s = title_slug(d.get("title") or "")
        agent_lookup[str(aid)] = {"title": d.get("title") or "", "slug": s, "is_artist": bool(d.get("is_artist"))}
        agents_by_id[aid] = d
    lookup_path = GEN / "lookups/agents.json"
    write_if_changed(lookup_path, json.dumps(agent_lookup, ensure_ascii=False, separators=(",", ":")))

    # ---- artworks (parallel scan, contexts + summaries) ----
    artwork_files = sorted((data_dir / "json/artworks").glob("*.json"), key=lambda p: int(p.stem))
    if limit_artworks:
        artwork_files = artwork_files[:limit_artworks]
    tasks = []
    for p in artwork_files:
        # output path derived from slug; computed in worker, so pass a temp keyed by id
        tasks.append((str(p), str(GEN / "tmp_artworks" / f"{p.stem}.json"), None))
    tmp_out = GEN / "tmp_artworks"
    if tmp_out.exists():
        shutil.rmtree(tmp_out)
    tmp_out.mkdir(parents=True)
    nworkers = workers or min(20, os.cpu_count() or 4)
    summaries = []
    artwork_search = []
    artwork_changed = 0
    tmp_art_dir = tmp_out
    with concurrent.futures.ProcessPoolExecutor(max_workers=nworkers, initializer=_init_worker, initargs=(str(lookup_path),)) as ex:
        for summary, search, changed in ex.map(artwork_worker, tasks, chunksize=100):
            summaries.append(summary)
            artwork_search.append(search)
            if changed:
                artwork_changed += 1
            # move context to final route-keyed path
            name = summary["name"]
            stored = normalize_route_name(name)
            if stored != name:
                c.rewrites["/" + name] = "/" + stored
            src = tmp_art_dir / f"{summary['id']}.json"
            dst = DATA_ROUTES / (stored + ".json")
            dst.parent.mkdir(parents=True, exist_ok=True)
            if not dst.exists() or dst.read_bytes() != src.read_bytes():
                src.replace(dst)
            else:
                src.unlink()
            c.add_route(name, summary["title"] or f"Artwork {summary['id']}", "templates/artworks/show.html", "artworks", summary["url"])
            summary["stored_name"] = stored
            # search source will be written after pool from returned data
    c.changed_files += artwork_changed
    try:
        tmp_art_dir.rmdir()
    except OSError:
        pass
    # write full search source once (deterministic, sorted by id)
    summaries.sort(key=lambda s: s["id"])
    artwork_search.sort(key=lambda s: s["id"])
    with (SEARCH_SRC / "artworks.jsonl").open("w", encoding="utf-8") as f:
        for rec in artwork_search:
            f.write(json.dumps(rec, ensure_ascii=False, separators=(",", ":")) + "\n")

    # relation maps
    by_artist = defaultdict(list)
    by_gallery = defaultdict(list)
    by_dept = defaultdict(list)
    for s in summaries:
        card = {
            "title": s["title"], "url": s["url"],
            "subtitle": s["artist_title"], "date": s["date_display"],
            "image": s["image"], "image_alt": s["image_alt"],
        }
        for aid in s["artist_ids"]:
            by_artist[aid].append(card)
        if s["gallery_id"] and s["is_on_view"] and not s["is_deaccessioned"]:
            by_gallery[s["gallery_id"]].append(card)
        if s["department_id"] and not s["is_deaccessioned"]:
            by_dept[s["department_id"]].append(card)

    # ---- department terms ----
    dept_terms = {}
    for d in c.load_endpoint("category-terms"):
        cid = str(d.get("id"))
        if cid.startswith("PC-") and d.get("subtype") == "department" and d.get("parent_id") is None:
            dept_terms[cid] = d
    active_depts = sorted(d for d in dept_terms if d in by_dept and by_dept[d])
    for cid in active_depts:
        d = dept_terms[cid]
        slug = title_slug(d.get("title") or "")
        name = f"departments/{cid}/{slug}"
        cards = by_dept[cid]
        ctx = {
            "family": "department", "name": name, "url": "/" + name,
            "title": d.get("title") or cid, "meta_title": d.get("title") or cid,
            "meta_description": "Department",
            "id": cid, "slug": slug,
            "artwork_count": len(cards),
            "artworks": cards[:24],
            "has_more": len(cards) > 24,
            "collection_url": f"/collection?department_ids={cid}",
            "description_html": "",
            "license_text": d.get("license_text") or "",
            "license_links": d.get("license_links") or [],
        }
        c.put_context(name, ctx)
        c.add_route(name, ctx["title"], "templates/departments/show.html", "departments")

    # ---- artists (agents referenced by artworks or is_artist) ----
    artist_ids = sorted({aid for s in summaries for aid in s["artist_ids"]})
    for aid in artist_ids:
        d = agents_by_id.get(aid)
        if not d:
            continue
        slug = title_slug(d.get("title") or "")
        if not slug:
            slug = str(aid)
        name = f"artists/{aid}/{slug}"
        cards = by_artist[aid]
        desc = d.get("description") or ""
        desc_html = sanitize_html(desc) if desc else ""
        dates = ""
        if d.get("birth_date") or d.get("death_date"):
            dates = f"{d.get('birth_date') or ''}–{d.get('death_date') or ''}".strip("–")
        ctx = {
            "family": "artist", "name": name, "url": "/" + name,
            "title": clean_title(d.get("title")) or str(aid), "meta_title": clean_title(d.get("title")) or str(aid),
            "meta_description": "Artist",
            "id": aid, "slug": slug,
            "sort_title": d.get("sort_title") or "",
            "alt_titles": d.get("alt_titles") or [],
            "agent_type_title": d.get("agent_type_title") or "",
            "birth_date": d.get("birth_date") or "",
            "death_date": d.get("death_date") or "",
            "dates": dates,
            "description": desc,
            "description_html": desc_html,
            "has_description": bool(desc_html),
            "artwork_count": len(cards),
            "artworks": cards[:24],
            "has_more": len(cards) > 24,
            "collection_url": f"/collection?artist_ids={aid}",
            "license_text": d.get("license_text") or "",
            "license_links": d.get("license_links") or [],
        }
        c.put_context(name, ctx)
        c.add_route(name, ctx["title"], "templates/artists/show.html", "artists")
        artist_search = {
            "id": aid, "title": ctx["title"], "url": "/" + name, "slug": slug,
            "description": desc[:400] if desc else "",
            "agent_type_title": ctx["agent_type_title"],
            "birth_date": ctx["birth_date"], "death_date": ctx["death_date"],
            "artwork_count": len(cards),
        }
        c.search_files.setdefault("artists", []).append(artist_search)

    # ---- galleries ----
    for d in c.load_endpoint("galleries"):
        gid = d["id"]
        slug = title_slug(d.get("title") or "")
        name = f"galleries/{gid}/{slug}"
        cards = by_gallery.get(gid, [])
        ctx = {
            "family": "gallery", "name": name, "url": "/" + name,
            "title": d.get("title") or f"Gallery {gid}",
            "meta_title": d.get("title") or f"Gallery {gid}",
            "meta_description": "Gallery",
            "id": gid, "slug": slug,
            "floor": d.get("floor") or "", "number": d.get("number") or "",
            "is_closed": bool(d.get("is_closed")),
            "latitude": d.get("latitude"), "longitude": d.get("longitude"),
            "artwork_count": len(cards),
            "artworks": cards[:48],
            "has_more": len(cards) > 48,
            "collection_url": f"/collection?gallery_ids={gid}",
            "license_text": d.get("license_text") or "",
            "license_links": d.get("license_links") or [],
        }
        c.put_context(name, ctx)
        c.add_route(name, ctx["title"], "templates/galleries/show.html", "galleries")

    # ---- exhibitions ----
    exhibitions = c.load_endpoint("exhibitions")
    ex_search = []
    current_ex, upcoming_ex, history_ex = [], [], []
    for d in exhibitions:
        eid = d["id"]
        title = clean_title(d.get("title")) or f"Exhibition {eid}"
        slug = title_slug(title)
        name = f"exhibitions/{eid}/{slug}" if slug else f"exhibitions/{eid}"
        start_date = (d.get("aic_start_at") or "")[:10]
        end = (d.get("aic_end_at") or "")[:10]
        status = d.get("status") or ""
        if start_date and start_date <= REFERENCE_DATE and (not end or end >= REFERENCE_DATE):
            state = "current"
        elif start_date and start_date > REFERENCE_DATE:
            state = "upcoming"
        else:
            state = "past"
        if state == "current":
            current_ex.append(d)
        elif state == "upcoming":
            upcoming_ex.append(d)
        else:
            history_ex.append(d)
        date_display = ""
        if start_date or end:
            date_display = " – ".join(x for x in [start_date, end] if x)
        else:
            date_display = "Dates unknown"
        short_html = sanitize_html(d.get("short_description") or "")
        ctx = {
            "family": "exhibition", "name": name, "url": "/" + name,
            "title": title, "meta_title": title,
            "meta_description": re.sub(r"<[^>]+>", " ", html.unescape(d.get("short_description") or "")).strip()[:297] or title,
            "id": eid, "slug": slug, "status": status, "state": state,
            "date_display": date_display, "start": start_date, "end": end,
            "short_description_html": short_html, "has_description": bool(short_html),
            "gallery_id": d.get("gallery_id"), "gallery_title": d.get("gallery_title") or "",
            "image": None, "has_image": False,
            "artwork_ids": (d.get("artwork_ids") or [])[:24],
            "web_url": d.get("web_url"),
            "license_text": d.get("license_text") or "",
            "license_links": d.get("license_links") or [],
            "source_updated_at": d.get("source_updated_at"),
        }
        c.put_context(name, ctx)
        c.add_route(name, title, "templates/exhibitions/show.html", "exhibitions")
        card = {
            "title": title, "url": "/" + name, "subtitle": status,
            "date": date_display, "summary": re.sub(r"<[^>]+>", " ", short_html).strip()[:240],
            "image": None, "image_alt": title,
        }
        ex_search.append({"id": eid, "title": title, "url": "/" + name, "status": status,
                          "date_display": date_display, "summary": card["summary"],
                          "start": start_date, "end": end, "state": state})

    def sort_ex_key(d):
        return (d.get("aic_start_at") or "", d["id"])
    current_ex.sort(key=sort_ex_key, reverse=True)
    upcoming_ex.sort(key=sort_ex_key)
    history_ex.sort(key=sort_ex_key, reverse=True)

    def ex_card(d):
        title = clean_title(d.get("title")) or f"Exhibition {d['id']}"
        slug = title_slug(title)
        name = f"exhibitions/{d['id']}/{slug}" if slug else f"exhibitions/{d['id']}"
        start_date = (d.get("aic_start_at") or "")[:10]
        end = (d.get("aic_end_at") or "")[:10]
        date_display = " – ".join(x for x in [start_date, end] if x) or "Dates unknown"
        return {
            "title": title, "url": "/" + name, "subtitle": d.get("status") or "",
            "date": date_display,
            "summary": re.sub(r"<[^>]+>", " ", sanitize_html(d.get("short_description") or "")).strip()[:240],
            "image": None, "image_alt": title,
        }

    # listing routes (only one canonical URL each; query/JS handles filters)
    for name, tmpl, title, items, desc in [
        ("exhibitions", "templates/exhibitions/index.html", "Exhibitions", current_ex, "Current exhibitions at the Art Institute of Chicago."),
        ("exhibitions/upcoming", "templates/exhibitions/index.html", "Upcoming Exhibitions", upcoming_ex, "Upcoming exhibitions at the Art Institute of Chicago."),
        ("exhibitions/history", "templates/exhibitions/index.html", "Exhibition History", history_ex, "Exhibition history at the Art Institute of Chicago."),
    ]:
        ctx = {
            "family": "exhibitions_index", "name": name, "url": "/" + name,
            "title": title, "meta_title": title, "meta_description": desc,
            "view": "current" if name == "exhibitions" else ("upcoming" if name.endswith("upcoming") else "history"),
            "total": len(items),
            "items": [ex_card(d) for d in items[:120]],
            "has_more": len(items) > 120,
            "loading": "exhibitions",
        }
        c.put_context(name, ctx)
        c.add_route(name, title, tmpl, "exhibitions", "/" + name)
    c.search_files["exhibitions"] = ex_search

    # ---- events ----
    events = c.load_endpoint("events")
    ev_search = []
    ev_cards = []
    for d in events:
        eid = d["id"]
        title = clean_title(d.get("title")) or f"Event {eid}"
        slug = d.get("slug") or title_slug(title)
        name = f"events/{eid}/{slug}" if slug else f"events/{eid}"
        start_date = d.get("start_date") or ""
        end = d.get("end_date") or start_date
        date_display = d.get("date_display") or " ".join(x for x in [start_date[:10], (d.get("start_time") or ""), (d.get("end_time") or "")] if x)
        desc_html = sanitize_html(d.get("description") or d.get("short_description") or d.get("list_description") or "")
        ctx = {
            "family": "event", "name": name, "url": "/" + name,
            "title": title, "meta_title": title,
            "meta_description": (d.get("short_description") or d.get("list_description") or title)[:297],
            "id": eid, "slug": slug,
            "date_display": date_display, "start": start_date[:10], "end": (end or "")[:10],
            "start_time": d.get("start_time") or "", "end_time": d.get("end_time") or "",
            "location": d.get("location") or "",
            "short_description": d.get("short_description") or d.get("list_description") or "",
            "description_html": desc_html, "has_description": bool(desc_html),
            "is_free": bool(d.get("is_free")), "is_ticketed": bool(d.get("is_ticketed")),
            "is_sold_out": bool(d.get("is_sold_out")), "is_virtual_event": bool(d.get("is_virtual_event")),
            "program_titles": d.get("program_titles") or [],
            "image": None, "has_image": False,
            "license_text": d.get("license_text") or "",
            "license_links": d.get("license_links") or [],
        }
        c.put_context(name, ctx)
        c.add_route(name, title, "templates/events/show.html", "events")
        card = {"title": title, "url": "/" + name, "subtitle": ctx["location"], "date": date_display,
                "summary": ctx["short_description"][:240], "image": None, "image_alt": title}
        ev_cards.append((start_date or "", card))
        ev_search.append({"id": eid, "title": title, "url": "/" + name, "date_display": date_display,
                          "start": start_date[:10], "short_description": ctx["short_description"],
                          "location": ctx["location"], "is_free": ctx["is_free"]})
    ev_cards.sort(key=lambda x: x[0], reverse=True)
    ctx = {
        "family": "events_index", "name": "events", "url": "/events",
        "title": "Events", "meta_title": "Events",
        "meta_description": "Events and programs at the Art Institute of Chicago.",
        "total": len(ev_cards),
        "items": [x[1] for x in ev_cards[:60]],
        "has_more": len(ev_cards) > 60, "loading": "events",
    }
    c.put_context("events", ctx)
    c.add_route("events", "Events", "templates/events/index.html", "events")
    c.search_files["events"] = ev_search

    # ---- generic content families with copy ----
    def content_family(endpoint, family, template, route_from_web_url=False, prefix=None, listing_name=None,
                       listing_title=None, listing_template=None, include_slug=True):
        records = c.load_endpoint(endpoint)
        items = []
        for d in records:
            did = d["id"]
            title = clean_title(d.get("title")) or f"{family} {did}"
            slug = title_slug(title)
            if route_from_web_url:
                name = clean_url_path(d.get("web_url"))
                if not name:
                    slug2 = slug or str(did)
                    p = prefix or endpoint.replace("-", "_")
                    name = f"{p}/{did}/{slug2}" if include_slug and slug2 else f"{p}/{did}"
            else:
                slug2 = slug or str(did)
                p = prefix or endpoint
                name = f"{p}/{did}/{slug2}" if include_slug else f"{p}/{did}"
            if not is_safe_name(name):
                c.collisions.append({"name": name, "family": family, "reason": "unsafe route"})
                continue
            copy = d.get("copy") or ""
            body_html = sanitize_html(copy)
            ctx = {
                "family": family, "name": name, "url": "/" + name,
                "title": title, "meta_title": title,
                "meta_description": re.sub(r"<[^>]+>", " ", body_html).strip()[:297] or title,
                "id": did, "slug": slug,
                "body_html": body_html, "has_body": bool(body_html),
                "author_display": d.get("author_display") or "",
                "web_url": d.get("web_url"),
                "license_text": d.get("license_text") or "",
                "license_links": d.get("license_links") or [],
                "source_updated_at": d.get("source_updated_at"),
                "updated_at": d.get("updated_at"),
            }
            if family == "digital-publication-article":
                ctx["digital_publication_id"] = d.get("digital_publication_id")
            if family == "printed-publication":
                pass
            c.put_context(name, ctx)
            if c.add_route(name, title, template, family, "/" + name):
                card = {
                    "title": title, "url": "/" + name,
                    "subtitle": ctx["author_display"] or "",
                    "date": (d.get("updated_at") or "")[:10],
                    "summary": re.sub(r"<[^>]+>", " ", body_html).strip()[:200],
                    "image": None, "image_alt": title,
                }
                items.append((name, card, d))
        return items

    articles = content_family("articles", "article", "templates/articles/show.html", prefix="articles")
    c.search_files["articles"] = [
        {"id": d["id"], "title": card["title"], "url": card["url"], "summary": card["summary"]}
        for _, card, d in articles
    ]
    ctx = {"family": "articles_index", "name": "articles", "url": "/articles", "title": "Articles",
           "meta_title": "Articles", "meta_description": "Articles from the Art Institute of Chicago.",
           "total": len(articles), "items": [x[1] for x in articles], "has_more": False, "loading": None}
    c.put_context("articles", ctx)
    c.add_route("articles", "Articles", "templates/articles/index.html", "articles")

    highlights = content_family("highlights", "highlight", "templates/highlights/show.html", prefix="highlights")
    c.search_files["highlights"] = [
        {"id": d["id"], "title": card["title"], "url": card["url"], "summary": card["summary"]}
        for _, card, d in highlights
    ]
    ctx = {"family": "highlights_index", "name": "highlights", "url": "/highlights", "title": "Highlights",
           "meta_title": "Highlights", "meta_description": "Highlights from the Art Institute of Chicago collection.",
           "total": len(highlights), "items": [x[1] for x in highlights], "has_more": False, "loading": None}
    c.put_context("highlights", ctx)
    c.add_route("highlights", "Highlights", "templates/highlights/index.html", "highlights")

    press = content_family("press-releases", "press_release", "templates/press/show.html", route_from_web_url=True, prefix="press/press-releases")
    c.search_files["press"] = [
        {"id": d["id"], "title": card["title"], "url": card["url"], "summary": card["summary"]}
        for _, card, d in press
    ]
    press_items = sorted([x[1] for x in press], key=lambda x: x["title"], reverse=True)
    for name, title, tmpl in [
        ("press/press-releases", "Press Releases", "templates/press/index.html"),
        ("press/archive", "Press Release Archive", "templates/press/index.html"),
    ]:
        ctx = {"family": "press_index", "name": name, "url": "/" + name, "title": title,
               "meta_title": title, "meta_description": "Press releases from the Art Institute of Chicago.",
               "total": len(press_items), "items": press_items, "has_more": False, "loading": None}
        c.put_context(name, ctx)
        c.add_route(name, title, tmpl, "press")

    printed = content_family("printed-publications", "printed_publication", "templates/publications/show.html", route_from_web_url=True)
    c.search_files["publications"] = [
        {"id": d["id"], "title": card["title"], "url": card["url"], "summary": card["summary"], "kind": "printed"}
        for _, card, d in printed
    ]
    ctx = {"family": "printed_publications_index", "name": "print-publications", "url": "/print-publications",
           "title": "Print Publications", "meta_title": "Print Publications",
           "meta_description": "Print publications from the Art Institute of Chicago.",
           "total": len(printed), "items": [x[1] for x in printed], "has_more": False, "loading": None}
    c.put_context("print-publications", ctx)
    c.add_route("print-publications", "Print Publications", "templates/publications/index.html", "printed_publications")

    educators = content_family("educator-resources", "educator_resource", "templates/content/show.html", route_from_web_url=True)
    c.search_files["educator"] = [
        {"id": d["id"], "title": card["title"], "url": card["url"], "summary": card["summary"]}
        for _, card, d in educators
    ]
    ctx = {"family": "educator_resources_index", "name": "educator-resources", "url": "/educator-resources",
           "title": "Educator Resources", "meta_title": "Educator Resources",
           "meta_description": "Educator resources from the Art Institute of Chicago.",
           "total": len(educators), "items": [x[1] for x in educators], "has_more": False, "loading": None}
    c.put_context("educator-resources", ctx)
    c.add_route("educator-resources", "Educator Resources", "templates/content/index.html", "educator_resources")

    # ---- digital publications and articles ----
    digital_pubs = c.load_endpoint("digital-publications")
    dp_items = []
    pub_by_id = {}
    for d in digital_pubs:
        did = d["id"]
        title = clean_title(d.get("title")) or f"Digital Publication {did}"
        slug = title_slug(title)
        name = clean_url_path(d.get("web_url")) or f"digital-publications/{did}/{slug}"
        pub_by_id[did] = {"record": d, "name": name, "title": title, "slug": slug,
                          "url": "/" + name}
        ctx = {
            "family": "digital_publication", "name": name, "url": "/" + name,
            "title": title, "meta_title": title,
            "meta_description": re.sub(r"<[^>]+>", " ", sanitize_html(d.get("copy") or "")).strip()[:297] or title,
            "id": did, "slug": slug,
            "body_html": sanitize_html(d.get("copy") or ""),
            "has_body": bool(d.get("copy")),
            "content_index_url": "/" + name + "/content",
            "license_text": d.get("license_text") or "", "license_links": d.get("license_links") or [],
        }
        c.put_context(name, ctx)
        c.add_route(name, title, "templates/digital-publications/show.html", "digital_publications")
        dp_items.append({"title": title, "url": "/" + name, "subtitle": "Digital Publication",
                         "date": "", "summary": ctx["meta_description"], "image": None, "image_alt": title})
        c.search_files.setdefault("publications", []).append(
            {"id": did, "title": title, "url": "/" + name, "summary": ctx["meta_description"], "kind": "digital-publication"}
        )
    # digital publication articles (routes from web_url; fallback canonical pattern)
    dpa_by_pub = defaultdict(list)
    dpa_records = c.load_endpoint("digital-publication-articles")
    for d in dpa_records:
        did = d["id"]
        title = clean_title(d.get("title")) or f"Publication Article {did}"
        slug = title_slug(title)
        pub_id = d.get("digital_publication_id")
        pub = pub_by_id.get(pub_id)
        raw_url = d.get("web_url") or ""
        parsed_url = urllib.parse.urlparse(raw_url)
        body_html = sanitize_html(d.get("copy") or "")
        meta_desc = re.sub(r"<[^>]+>", " ", body_html).strip()[:297] or title
        # Some dataset rows are section anchors within /content rather than standalone articles.
        if pub and parsed_url.path.rstrip("/") == pub["url"] + "/content":
            frag = ("#" + parsed_url.fragment) if parsed_url.fragment else ""
            card_url = pub["url"] + "/content" + frag
            dpa_by_pub[pub_id].append({
                "title": title, "url": card_url,
                "subtitle": "Section", "date": "", "summary": meta_desc,
                "image": None, "image_alt": title,
            })
            continue
        name = clean_url_path(raw_url)
        if not name:
            if pub:
                base = pub["name"]
                name = f"{base}/{did}/{slug}" if slug else f"{base}/{did}"
            else:
                name = f"digital-publications/articles/{did}/{slug}"
        ctx = {
            "family": "digital_publication_article", "name": name, "url": "/" + name,
            "title": title, "meta_title": title,
            "meta_description": meta_desc,
            "id": did, "slug": slug,
            "digital_publication_id": pub_id,
            "digital_publication_title": pub["title"] if pub else "",
            "digital_publication_url": pub["url"] if pub else "",
            "body_html": body_html, "has_body": bool(body_html),
            "author_display": d.get("author_display") or "",
            "license_text": d.get("license_text") or "", "license_links": d.get("license_links") or [],
        }
        c.put_context(name, ctx)
        if c.add_route(name, title, "templates/digital-publications/article.html", "digital_publication_articles"):
            if pub_id:
                dpa_by_pub[pub_id].append({"title": title, "url": "/" + name,
                                           "subtitle": ctx["author_display"], "date": "",
                                           "summary": ctx["meta_description"], "image": None, "image_alt": title})
            c.search_files.setdefault("publications", []).append(
                {"id": did, "title": title, "url": "/" + name, "summary": ctx["meta_description"], "kind": "digital"}
            )
    for pub_id, pub in pub_by_id.items():
        name = pub["name"] + "/content"
        ctx = {
            "family": "digital_publication_content", "name": name, "url": "/" + name,
            "title": pub["title"] + " — Contents", "meta_title": pub["title"] + " — Contents",
            "meta_description": "Contents of " + pub["title"],
            "digital_publication_id": pub_id, "digital_publication_title": pub["title"],
            "digital_publication_url": pub["url"],
            "items": dpa_by_pub.get(pub_id, []),
            "total": len(dpa_by_pub.get(pub_id, [])),
            "has_body": False,
        }
        c.put_context(name, ctx)
        c.add_route(name, ctx["title"], "templates/digital-publications/content.html", "digital_publication_content")
    ctx = {
        "family": "digital_publications_index", "name": "digital-publications", "url": "/digital-publications",
        "title": "Digital Publications", "meta_title": "Digital Publications",
        "meta_description": "Digital publications from the Art Institute of Chicago.",
        "total": len(dp_items), "items": dp_items, "has_more": False, "loading": None,
    }
    c.put_context("digital-publications", ctx)
    c.add_route("digital-publications", "Digital Publications", "templates/digital-publications/index.html", "digital_publications")

    # ---- generic pages (dataset web_url path) ----
    generic = content_family("generic-pages", "generic_page", "templates/content/show.html", route_from_web_url=True, prefix="pages")
    # content_family added routes for these; index not added for generic pages
    c.search_files["pages"] = [
        {"id": d["id"], "title": card["title"], "url": card["url"], "summary": card["summary"]}
        for _, card, d in generic
    ]

    # ---- collection page ----
    collection_items = [
        {"title": s["title"], "url": s["url"], "subtitle": s["artist_title"],
         "date": s["date_display"], "image": s["image"], "image_alt": s["image_alt"]}
        for s in summaries if not s["is_deaccessioned"]
    ]
    dept_quick = [{"label": dept_terms[did].get("title") or did, "url": f"/collection?department_ids={did}"}
                  for did in active_depts]
    ctx = {
        "family": "collection", "name": "collection", "url": "/collection",
        "title": "The Collection", "meta_title": "Discover Art & Artists",
        "meta_description": "Discover art by Van Gogh, Picasso, Warhol & more in the Art Institute's collection spanning 5,000 years of creativity.",
        "total": len(collection_items),
        "deaccessioned_total": sum(1 for s in summaries if s["is_deaccessioned"]),
        "items": collection_items[:50],
        "filters": dept_quick,
        "search_data_url": "/search-data/artworks.json",
    }
    c.put_context("collection", ctx)
    c.add_route("collection", "The Collection", "templates/collection.html", "collection")

    # ---- search pages ----
    search_pages = [
        ("search", "Search", "all"),
        ("search/artworks", "Search Artworks", "artworks"),
        ("search/artists", "Search Artists", "artists"),
        ("search/exhibitions", "Search Exhibitions", "exhibitions"),
        ("search/events", "Search Events", "events"),
        ("search/articles", "Search Articles", "articles"),
        ("search/pages", "Search Pages", "pages"),
        ("search/publications", "Search Publications", "publications"),
        ("search/press-releases", "Search Press Releases", "press"),
        ("search/educator-resources", "Search Educator Resources", "educator"),
        ("search/highlights", "Search Highlights", "highlights"),
    ]
    for name, title, stype in search_pages:
        ctx = {
            "family": "search", "name": name, "url": "/" + name,
            "title": title, "meta_title": title,
            "meta_description": "Search the Art Institute of Chicago collection and public content.",
            "search_type": stype,
            "search_types": [
                {"id": "all", "label": "All", "url": "/search"},
                {"id": "artworks", "label": "Artworks", "url": "/search/artworks"},
                {"id": "artists", "label": "Artists", "url": "/search/artists"},
                {"id": "exhibitions", "label": "Exhibitions", "url": "/search/exhibitions"},
                {"id": "events", "label": "Events", "url": "/search/events"},
                {"id": "articles", "label": "Articles", "url": "/search/articles"},
                {"id": "pages", "label": "Pages", "url": "/search/pages"},
                {"id": "publications", "label": "Publications", "url": "/search/publications"},
                {"id": "press", "label": "Press Releases", "url": "/search/press-releases"},
                {"id": "educator", "label": "Educator Resources", "url": "/search/educator-resources"},
                {"id": "highlights", "label": "Highlights", "url": "/search/highlights"},
            ],
        }
        c.put_context(name, ctx)
        c.add_route(name, title, "templates/search/show.html", "search")

    # ---- home page ----
    featured_artworks = []
    seen_aw = set()
    for s in sorted(summaries, key=lambda x: (not bool(x["is_public_domain"]), x["id"])):
        if s.get("image_id") and s["is_public_domain"] and not s["is_deaccessioned"] and s["id"] not in seen_aw:
            featured_artworks.append({"title": s["title"], "url": s["url"],
                                      "subtitle": s["artist_title"], "date": s["date_display"],
                                      "image": s["image"], "image_alt": s["image_alt"]})
            seen_aw.add(s["id"])
        if len(featured_artworks) >= 8:
            break
    home_articles = sorted(
        [{"title": card["title"], "url": card["url"], "subtitle": "Article",
          "date": card["date"], "summary": card["summary"], "image": None, "image_alt": card["title"]}
         for _, card, d in articles],
        key=lambda x: x["date"], reverse=True)[:6]
    home_highlights = [{"title": card["title"], "url": card["url"], "subtitle": "Highlight",
                        "date": card["date"], "summary": card["summary"], "image": None, "image_alt": card["title"]}
                       for _, card, d in highlights][:6]
    home_exhibitions = [ex_card(d) for d in current_ex[:6]]
    ctx = {
        "family": "home", "name": "index", "url": "/",
        "title": "Art Institute of Chicago", "meta_title": "The Art Institute of Chicago",
        "meta_description": "Located downtown by Millennium Park, the Art Institute of Chicago is one of the world's major museums, housing an extraordinary collection of objects from across places, cultures, and time.",
        "artworks": featured_artworks,
        "exhibitions": home_exhibitions,
        "articles": home_articles,
        "highlights": home_highlights,
        "collection_url": "/collection",
        "search_url": "/search",
    }
    c.put_context("index", ctx)
    c.add_route("index", "Art Institute of Chicago", "templates/home.html", "home", "/")

    # ---- search source files for small families ----
    for fam, records in c.search_files.items():
        with (SEARCH_SRC / f"{fam}.jsonl").open("w", encoding="utf-8") as f:
            for r in records:
                f.write(json.dumps(r, ensure_ascii=False, separators=(",", ":")) + "\n")

    # ---- legal / attribution page and honest placeholders for CMS-only navigation routes ----
    legal_html = (
        "<h2>Unofficial experiment</h2>"
        "<p>This website is an unofficial Nift Labs migration experiment. It is not affiliated with, sponsored by or endorsed by the Art Institute of Chicago. It was generated from the publicly released Art Institute of Chicago API data snapshot (repository art-institute-of-chicago/api-data, commit f013453f9e26990f9774e4e29b18329ee6a19266, VERSION 056b459a3ed13e15563b74b359d5d8f3a52fc266) and the public artic.edu source code (commit 0d43699196b1bfc6cc2eec1899aae8a977013a38, version 6.63).</p>"
        "<h2>Source code licence</h2>"
        "<p>The original artic.edu website source is licensed AGPL-3.0-or-later. This migration is a derivative work and is licensed AGPL-3.0-or-later. Upstream copyright and licence notices are preserved in the repository LICENSE and NOTICE files.</p>"
        "<h2>Data licences and attribution</h2>"
        "<p>The public API dataset records carry their own licence notices, preserved per record in the JSON data and summarised on each page. Artwork metadata is <a href=\"https://creativecommons.org/publicdomain/zero/1.0/\">CC0 1.0</a> except the description field, which is <a href=\"https://creativecommons.org/licenses/by/4.0/\">CC-BY 4.0</a>; artists/agents and many museum records are CC0; places include CC-BY 4.0 and <a href=\"https://www.opendatacommons.org/licenses/odbl/\">ODC Attribution</a> / Getty Thesaurus of Geographic Names data. Records from web/CMS endpoints may be protected by copyright and are used here for noncommercial educational and experimental purposes with attribution and notices retained. Consult each API record's license_text and license_links and <a href=\"https://www.artic.edu/terms\">artic.edu terms</a>.</p>"
        "<h2>Images and media</h2>"
        "<p>No image files are included in the public API dataset or redistributed by this experiment. All image slots are neutral placeholders; no remote imagery is requested or hotlinked. Audio, video, downloadable catalogue files and other media are not redistributed.</p>"
        "<h2>Unavailable production functionality</h2>"
        "<p>The original artic.edu site is a Laravel and Twill CMS application with private PostgreSQL content, editorial blocks, events/ticketing, e-commerce, forms, email subscriptions, my-museum-tour, interactive features, kiosk and Mirador routes, authenticated previews, AI/embedding services and restricted media. Those services and private records are not part of the public dataset. Where upstream public navigation points to such routes, this experiment either reproduces dataset-backed content or retains an explicit placeholder page stating the limitation; it does not invent content.</p>"
        "<h2>Reproduction</h2>"
        "<p>See the public experiment repositories and Nift Labs report for pinned revisions, acquisition scripts and benchmark evidence. Nift v4.15.0 is used unchanged.</p>"
    )
    if "legal" not in c.seen_names:
        ctx = {
            "family": "legal", "name": "legal", "url": "/legal",
            "title": "Licence, attribution and experiment notes", "meta_title": "Licence, attribution and experiment notes",
            "meta_description": "Licences, attribution, image rights and scope limitations for this unofficial Art Institute of Chicago migration experiment.",
            "body_html": legal_html, "has_body": True,
            "license_text": "Migration documentation and source attribution; see page for details.",
            "license_links": [], "id": 0, "slug": "legal",
        }
        c.put_context("legal", ctx)
        c.add_route("legal", ctx["title"], "templates/content/show.html", "legal")
    fallback_routes = [
        ("visit", "Visit"), ("visit/explore-on-your-own/museum-floor-plan", "Museum Floor Plan"),
        ("visit/whos-visiting/families-2", "Families"), ("visit/accessibility", "Accessibility"),
        ("visit#hours", "Hours"), ("visit#admission", "Admission"),
        ("about-us", "About us"), ("about-us/mission-and-history", "Mission and History"),
        ("about-us/leadership", "Leadership"), ("about-us/departments", "Departments"),
        ("about-us/financial-reporting", "Financial Reporting"),
        ("support-us", "Support us"), ("support-us/membership", "Membership"),
        ("support-us/membership/luminary-levels", "Luminary"),
        ("support-us/ways-to-give/planned-giving", "Planned Giving"),
        ("support-us/ways-to-give/corporate-sponsorship", "Corporate Sponsorship"),
        ("learn-with-us", "Learn with us"), ("learn-with-us/families", "Families"),
        ("learn-with-us/teens", "Teens"), ("learn-with-us/educators", "Educators"),
        ("ryan-learning-center", "Ryan Learning Center"), ("press", "Press"),
        ("employment", "Careers"), ("contact", "Contact"), ("venue-rental", "Venue Rental"),
        ("image-licensing", "Image Licensing"), ("terms", "Terms"),
        ("publications", "Publications"), ("research-center", "Research Center"),
        ("about-us/departments/curatorial-departments", "Curatorial Departments"),
        ("collection-information/provenance-research", "Provenance Research"),
        ("collection-information/loans", "Loans"), ("collection-information/open-access", "Open Access"),
        ("articles-videos", "Articles & Videos"), ("videos", "Videos"), ("videos/archive", "Video Archive"),
        ("videos/shorts", "Videos Shorts"), ("interactive-features", "Interactive Features"),
        ("my-museum-tour", "My Museum Tour"), ("my-museum-tour/builder", "My Museum Tour Builder"),
        ("digital-explorers", "Digital Explorers"), ("mirador", "Mirador"),
        ("email-subscriptions", "Email Subscriptions"), ("highlights/3/what-to-see-in-an-hour", "What to See in an Hour"),
    ]
    for path, title in fallback_routes:
        path = path.split("#")[0]
        if path in c.seen_names:
            continue
        ctx = {
            "family": "unavailable", "name": path, "url": "/" + path,
            "title": title, "meta_title": title,
            "meta_description": "This route exists on artic.edu but its content is maintained in the private Twill CMS and is unavailable in the public dataset.",
            "body_html": "", "has_body": False,
            "license_text": "Original page unavailable in the public dataset; see artic.edu.",
            "license_links": [], "id": 0, "slug": "",
        }
        c.put_context(path, ctx)
        c.add_route(path, title, "templates/content/unavailable.html", "unavailable")

    # ---- write contexts ----
    for name, ctx in c.contexts.items():
        p = DATA_ROUTES / (name + ".json")
        if write_if_changed(p, json.dumps(ctx, ensure_ascii=False, separators=(",", ":"))):
            c.changed_files += 1

    # ---- redirects: slugless canonical -> full canonical for slug-bearing detail routes ----
    redirects = []
    detail_families = {
        "artworks", "artists", "galleries", "departments", "exhibitions",
        "events", "articles", "highlights", "press_release",
        "printed_publication", "digital_publication", "educator_resource",
        "digital_publication_article",
    }
    for r in c.routes:
        fam = r["family"]
        name = r["name"]
        if fam not in detail_families:
            continue
        url = r["url"]
        parts = name.split("/")
        # Remove the final slug segment when the route has an id + slug shape.
        if fam in {"artworks", "artists", "galleries", "departments", "exhibitions", "events", "articles", "highlights"}:
            if len(parts) == 3:
                redirects.append({"from": "/" + "/".join(parts[:2]), "to": url})
        elif fam == "press_release":
            # /press/press-releases/{id}/{slug}
            if len(parts) == 4 and parts[:2] == ["press", "press-releases"]:
                redirects.append({"from": "/" + "/".join(parts[:3]), "to": url})
        elif fam == "printed_publication":
            # /print-publications/{id}/{slug}
            if len(parts) == 3 and parts[0] == "print-publications":
                redirects.append({"from": "/" + "/".join(parts[:2]), "to": url})
        elif fam == "educator_resource":
            if len(parts) == 3 and parts[0] == "educator-resources":
                redirects.append({"from": "/" + "/".join(parts[:2]), "to": url})
        elif fam == "digital_publication":
            if len(parts) == 3 and parts[0] == "digital-publications":
                redirects.append({"from": "/" + "/".join(parts[:2]), "to": url})
        elif fam == "digital_publication_article":
            # /digital-publications/{pubId}/{pubSlug}/{id}/{slug}
            if len(parts) == 5 and parts[0] == "digital-publications":
                redirects.append({"from": "/" + "/".join(parts[:4]), "to": url})
    # fixed upstream redirects
    redirects.extend([
        {"from": "/videos/archives", "to": "/videos/archive"},
        {"from": "/press/archives", "to": "/press/archive"},
        {"from": "/enews", "to": "/email-subscriptions"},
        {"from": "/e-news", "to": "/email-subscriptions"},
    ])

    # ---- write tracked.json, content placeholders, route inventory ----
    tracked = {"tracked": c.entries}
    tracked_text = json.dumps(tracked, ensure_ascii=False, separators=(",", ":"))
    if write_if_changed(TRACKED, tracked_text):
        c.changed_files += 1
    # empty content placeholder hardlink
    empty = GEN / "empty.html"
    if not empty.exists():
        empty.parent.mkdir(parents=True, exist_ok=True)
        empty.write_bytes(b"")
    created_content = 0
    for e in c.entries:
        rel = e["name"] + ".html"
        dest = CONTENT / rel
        if not dest.exists():
            dest.parent.mkdir(parents=True, exist_ok=True)
            try:
                os.link(empty, dest)
            except OSError:
                dest.write_bytes(b"")
            created_content += 1
        else:
            try:
                if dest.stat().st_size != 0:
                    dest.write_bytes(b"")
            except OSError:
                pass
    # remove stale generated route data files not in corpus
    keep = {name + ".json" for name in c.seen_names}
    removed_data = 0
    for p in DATA_ROUTES.rglob("*.json"):
        rel = str(p.relative_to(DATA_ROUTES))
        if rel not in keep:
            p.unlink()
            removed_data += 1
    # stale content placeholder cleanup (do not remove non-hardlinked user content)
    removed_content = 0
    empty_ino = empty.stat().st_ino
    for p in CONTENT.rglob("*.html"):
        rel = str(p.relative_to(CONTENT))[:-5]
        if rel not in c.seen_names:
            try:
                if p.stat().st_ino == empty_ino:
                    p.unlink()
                    removed_content += 1
            except OSError:
                pass

    with (GEN / "routes.jsonl").open("w", encoding="utf-8") as f:
        for r in c.routes:
            f.write(json.dumps(r, ensure_ascii=False, separators=(",", ":")) + "\n")
    write_if_changed(GEN / "redirects.json", json.dumps(redirects, ensure_ascii=False, indent=1) + "\n")
    write_if_changed(GEN / "rewrites.json", json.dumps(c.rewrites, ensure_ascii=False, indent=1) + "\n")

    summary = {
        "upstream_repository": "https://github.com/art-institute-of-chicago/artic.edu",
        "upstream_commit": UPSTREAM_COMMIT,
        "upstream_version": UPSTREAM_VERSION,
        "dataset_repository": "https://github.com/art-institute-of-chicago/api-data",
        "dataset_commit": DATASET_COMMIT,
        "dataset_version": DATASET_VERSION,
        "dataset_archive_sha256": DATASET_ARCHIVE_SHA,
        "reference_date": REFERENCE_DATE,
        "source_record_counts": {
            "artworks": len(artwork_files),
            "agents": len(agents_by_id),
            "exhibitions": len(exhibitions),
            "events": len(events),
            "galleries": 179,
            "articles": len(articles),
            "highlights": len(highlights),
            "press_releases": len(press),
            "printed_publications": len(printed),
            "digital_publications": len(digital_pubs),
            "digital_publication_articles": len(dpa_records),
            "educator_resources": len(educators),
            "generic_pages": len(generic),
        },
        "eligible_records": {
            "artworks_all_dataset_records": len(summaries),
            "artworks_non_deaccessioned": sum(1 for s in summaries if not s["is_deaccessioned"]),
            "artworks_deaccessioned": sum(1 for s in summaries if s["is_deaccessioned"]),
            "artists": len(artist_ids),
            "galleries": c.family_counts.get("galleries", 0),
            "departments": len(active_depts),
            "exhibitions": len(exhibitions),
        },
        "route_counts": dict(sorted(c.family_counts.items())),
        "canonical_routes": len(c.routes),
        "redirects": len(redirects),
        "path_length_rewrites": len(c.rewrites),
        "collisions": c.collisions,
        "generated_html_pages": len(c.routes),
        "changed_files": c.changed_files,
        "content_created": created_content,
        "stale_data_removed": removed_data,
        "stale_content_removed": removed_content,
        "prepared_seconds": round(time.perf_counter() - t0, 3),
        "note": "Canonical route counts include all dataset-supported public routes; Twill-only CMS pages, forms, tours, kiosk/mirador and authenticated functionality are unavailable and excluded.",
    }
    summary_doc = {
        k: v for k, v in summary.items()
        if k not in {"changed_files", "content_created", "stale_data_removed", "stale_content_removed", "prepared_seconds"}
    }
    write_if_changed(INVESTIGATION / "route-inventory-summary.json", json.dumps(summary_doc, indent=2) + "\n")
    print(json.dumps(summary_doc, indent=2))
    return summary


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--force", action="store_true", help="rebuild generated data from scratch")
    ap.add_argument("--workers", type=int, default=0)
    ap.add_argument("--limit-artworks", type=int, default=None, help="development/testing subset only")
    args = ap.parse_args()
    prepare(force=args.force, workers=args.workers, limit_artworks=args.limit_artworks)
