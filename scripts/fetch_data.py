#!/usr/bin/env python3
"""Acquire and validate the pinned Art Institute of Chicago public dataset.

Pin:
  repository https://github.com/art-institute-of-chicago/api-data
  commit     f013453f9e26990f9774e4e29b18329ee6a19266 (2026-12-13)
  VERSION    056b459a3ed13e15563b74b359d5d8f3a52fc266
  archive    https://artic-api-data.s3.amazonaws.com/artic-api-data.tar.bz2
  sha256     dbd50658501b2347abb28e65ba407fc8a73a037e97e772e02d71b044130e0169

The archive is ~120 MiB compressed and ~2.7 GiB extracted. It contains the
pinned checkout (.git included) and individual JSON records for every endpoint.
No live API is queried.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import sys
import tarfile
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA_URL = "https://artic-api-data.s3.amazonaws.com/artic-api-data.tar.bz2"
ARCHIVE_SHA256 = "dbd50658501b2347abb28e65ba407fc8a73a037e97e772e02d71b044130e0169"
DATASET_COMMIT = "f013453f9e26990f9774e4e29b18329ee6a19266"
DATASET_VERSION = "056b459a3ed13e15563b74b359d5d8f3a52fc266"
EXPECTED_COUNTS = {
    "artworks": 140127,
    "agents": 17017,
    "galleries": 179,
    "exhibitions": 6267,
    "events": 2941,
    "articles": 590,
    "highlights": 52,
    "generic-pages": 217,
    "press-releases": 400,
    "printed-publications": 219,
    "digital-publications": 23,
    "digital-publication-articles": 42,
    "educator-resources": 68,
    "category-terms": 11098,
}


def sha256_file(path: Path, chunk: int = 1024 * 1024) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        while True:
            b = f.read(chunk)
            if not b:
                break
            h.update(b)
    return h.hexdigest()


def download(url: str, target: Path) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_suffix(target.suffix + ".part")
    print(f"downloading {url} -> {target}")
    with urllib.request.urlopen(url, timeout=120) as r, tmp.open("wb") as f:
        total = int(r.headers.get("Content-Length") or 0)
        done = 0
        last = time.time()
        while True:
            chunk = r.read(1024 * 1024)
            if not chunk:
                break
            f.write(chunk)
            done += len(chunk)
            if time.time() - last > 5:
                pct = f"{done * 100 / total:.1f}%" if total else "?"
                print(f"  {done / 1048576:.1f} MiB ({pct})")
                last = time.time()
    tmp.replace(target)


def verify_archive(archive: Path) -> None:
    if not archive.exists():
        raise SystemExit(f"archive missing: {archive}")
    digest = sha256_file(archive)
    if digest != ARCHIVE_SHA256:
        raise SystemExit(
            f"archive sha256 mismatch: {digest} != {ARCHIVE_SHA256}"
        )
    with tarfile.open(archive, "r:bz2") as tf:
        names = tf.getnames()
    if not any(n.rstrip("/") == "artic-api-data" or n.startswith("artic-api-data/") for n in names):
        raise SystemExit("archive does not contain artic-api-data/ root")
    prefix = {n.split("/")[0] for n in names if n}
    if len(prefix) != 1:
        raise SystemExit(f"unexpected archive roots: {sorted(prefix)[:5]}")


def extracted_data_dir(data_root: Path) -> Path:
    return data_root / "artic-api-data"


def validate_extracted(data_root: Path) -> None:
    d = extracted_data_dir(data_root)
    version = (d / "VERSION").read_text().strip()
    if version != DATASET_VERSION:
        raise SystemExit(f"dataset VERSION mismatch: {version} != {DATASET_VERSION}")
    info = json.loads((d / "json/info.json").read_text())
    api_version = info.get("artworks", {}).get("version")
    counts = {}
    for endpoint, expected in EXPECTED_COUNTS.items():
        p = d / "json" / endpoint
        n = sum(1 for x in p.iterdir() if x.suffix == ".json")
        counts[endpoint] = n
        if n != expected:
            raise SystemExit(
                f"endpoint count mismatch for {endpoint}: {n} != {expected}; "
                "dataset revision changed or extraction incomplete"
            )
    # The archive's embedded .git checkout records the dataset repository commit.
    git_head = d / ".git/HEAD"
    head = None
    if git_head.exists():
        ref = git_head.read_text().strip()
        if ref.startswith("ref: "):
            ref_name = ref[5:]
            ref_file = d / ".git" / ref_name
            if ref_file.exists():
                head = ref_file.read_text().strip()
            else:
                packed = d / ".git/packed-refs"
                if packed.exists():
                    for line in packed.read_text().splitlines():
                        if line.startswith("#") or not line.strip():
                            continue
                        parts = line.split()
                        if len(parts) == 2 and parts[1] in (ref_name, "refs/heads/" + ref_name):
                            head = parts[0]
                            break
        else:
            head = ref
    if head is None:
        raise SystemExit("cannot determine dataset commit from archive .git checkout")
    if head != DATASET_COMMIT:
        raise SystemExit(f"dataset git commit mismatch: {head} != {DATASET_COMMIT}")
    provenance = {
        "repository": "https://github.com/art-institute-of-chicago/api-data",
        "commit": DATASET_COMMIT,
        "version": version,
        "archive_url": DATA_URL,
        "archive_sha256": ARCHIVE_SHA256,
        "api_info_version": api_version,
        "record_counts": counts,
        "extracted_dir": str(d.relative_to(ROOT)) if d.is_relative_to(ROOT) else str(d),
    }
    (data_root / "provenance.json").write_text(json.dumps(provenance, indent=2) + "\n")
    (data_root / ".validated").write_text(json.dumps({"sha256": ARCHIVE_SHA256, "commit": DATASET_COMMIT}) + "\n")
    print(json.dumps(provenance, indent=2))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-dir", default=os.environ.get("ARTIC_DATA_DIR", str(ROOT / ".data")))
    ap.add_argument("--archive", default=None, help="use an existing local archive")
    ap.add_argument("--force", action="store_true", help="re-download/re-extract")
    ap.add_argument("--validate-only", action="store_true")
    args = ap.parse_args()
    data_root = Path(args.data_dir).resolve()
    data_root.mkdir(parents=True, exist_ok=True)
    archive = Path(args.archive).resolve() if args.archive else data_root / "artic-api-data.tar.bz2"
    extracted = extracted_data_dir(data_root)

    if args.validate_only:
        validate_extracted(data_root)
        return 0

    if args.force and extracted.exists():
        shutil.rmtree(extracted)
    marker = data_root / ".validated"
    if extracted.exists() and marker.exists() and not args.force and not args.archive:
        try:
            validate_extracted(data_root)
            print("dataset already validated (use --force to refresh)")
            return 0
        except SystemExit:
            shutil.rmtree(extracted)
    if not archive.exists():
        if args.archive:
            raise SystemExit(f"supplied archive not found: {archive}")
        download(DATA_URL, archive)
    verify_archive(archive)
    if not extracted.exists():
        print(f"extracting {archive} -> {extracted}")
        tmp = data_root / ".extract-tmp"
        if tmp.exists():
            shutil.rmtree(tmp)
        tmp.mkdir()
        with tarfile.open(archive, "r:bz2") as tf:
            tf.extractall(tmp, filter="fully_trusted")
        (tmp / "artic-api-data").replace(extracted)
        shutil.rmtree(tmp)
    validate_extracted(data_root)
    marker.write_text(json.dumps({"sha256": ARCHIVE_SHA256}) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
