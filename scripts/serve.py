#!/usr/bin/env python3
"""Local verification server for a Nift migration output.

Serves public/assets directly, clean canonical routes from the generated route
manifest, slugless redirects with 301, and overlong-path rewrites. This mirrors
the static server rewrite contract documented in README.md; it is not the
production benchmarking server.
"""
from __future__ import annotations

import argparse
import json
import mimetypes
import os
import posixpath
import sys
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import quote, unquote, urlsplit

ROOT = Path(__file__).resolve().parents[1]
PUBLIC = ROOT / "public"
GEN = ROOT / "generated"


def load_maps():
    routes = {}
    route_names = set()
    p = GEN / "routes.jsonl"
    if p.exists():
        for line in p.read_text().splitlines():
            if line.strip():
                r = json.loads(line)
                routes[r["url"].rstrip("/") or "/"] = r["name"]
                route_names.add(r["name"])
    redirects = {}
    p = GEN / "redirects.json"
    if p.exists():
        for r in json.loads(p.read_text()):
            redirects[r["from"].rstrip("/") or "/"] = r["to"]
    rewrites = {}
    p = GEN / "rewrites.json"
    if p.exists():
        rewrites = {k.rstrip("/") or "/": v for k, v in json.loads(p.read_text()).items()}
    return routes, redirects, rewrites, route_names


class Handler(BaseHTTPRequestHandler):
    server_version = "NiftMigrationVerifier/1.0"
    protocol_version = "HTTP/1.1"
    routes = {}
    route_names = set()
    redirects = {}
    rewrites = {}

    def log_message(self, fmt, *args):
        if os.environ.get("VERIFY_SERVER_LOG"):
            sys.stderr.write("%s - %s\n" % (self.address_string(), fmt % args))

    def do_HEAD(self):
        self.respond(head=True)

    def do_GET(self):
        self.respond(head=False)

    def respond(self, head=False):
        split = urlsplit(self.path)
        raw_path = unquote(split.path)
        if raw_path != "/" and raw_path.endswith("/"):
            raw_path = raw_path  # allow directory-style asset requests; page paths have no trailing slash
        path = posixpath.normpath(raw_path)
        if not path.startswith("/"):
            path = "/" + path
        if ".." in raw_path.split("/"):
            self.send_error(400)
            return
        key = path.rstrip("/") or "/"
        if key in self.redirects:
            target = self.redirects[key]
            ts = urlsplit(target)
            target = quote(unquote(ts.path), safe="/:@!$&'()*+,;=-._~%") + (("?" + ts.query) if ts.query else "")
            if split.query:
                target += ("&" if "?" in target else "?") + split.query
            self.send_response(301)
            self.send_header("Location", target)
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        target_key = key
        if key in self.rewrites:
            target_key = self.rewrites[key].rstrip("/") or "/"
        name = self.routes.get(target_key)
        if name is None and target_key.startswith("/") and target_key[1:] in self.route_names:
            name = target_key[1:]
        file_path = None
        if name is not None:
            file_path = PUBLIC / (name + ".html")
        else:
            # static asset lookup under public/ (assets, favicon, _redirects)
            candidate = (PUBLIC / path.lstrip("/")).resolve()
            try:
                candidate.relative_to(PUBLIC.resolve())
            except ValueError:
                self.send_error(403)
                return
            if candidate.is_file():
                file_path = candidate
            elif path in ("/", "/index.html"):
                file_path = PUBLIC / "index.html"
        if not file_path or not file_path.is_file():
            body = b"<!doctype html><html><head><meta charset=utf-8><title>404 Not Found</title></head><body><h1>404 Not Found</h1><p>The requested path is not in the generated route inventory.</p></body></html>"
            self.send_response(404)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            if not head:
                self.wfile.write(body)
            return
        try:
            data = file_path.read_bytes()
        except OSError:
            self.send_error(500)
            return
        ctype, _ = mimetypes.guess_type(str(file_path))
        if file_path.suffix == ".html":
            ctype = "text/html; charset=utf-8"
        elif file_path.suffix == ".json":
            ctype = "application/json; charset=utf-8"
        elif file_path.suffix == ".svg":
            ctype = "image/svg+xml"
        elif file_path.suffix == ".css":
            ctype = "text/css; charset=utf-8"
        elif file_path.suffix == ".js":
            ctype = "text/javascript; charset=utf-8"
        self.send_response(200)
        self.send_header("Content-Type", ctype or "application/octet-stream")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        if not head:
            self.wfile.write(data)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8080)
    ap.add_argument("--host", default="127.0.0.1")
    args = ap.parse_args()
    Handler.routes, Handler.redirects, Handler.rewrites, Handler.route_names = load_maps()
    httpd = ThreadingHTTPServer((args.host, args.port), Handler)
    print(f"serving {PUBLIC} on http://{args.host}:{args.port} ({len(Handler.routes)} routes, {len(Handler.redirects)} redirects, {len(Handler.rewrites)} rewrites)", flush=True)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
