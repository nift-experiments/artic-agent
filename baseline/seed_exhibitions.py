#!/usr/bin/env python3
"""Emit idempotent SQL seed rows for the local baseline exhibitions table.

Reads the pinned public dataset extracted by scripts/fetch_data.py and writes
one INSERT ... ON CONFLICT row per dataset exhibition to stdout. Pipe into the
baseline PostgreSQL database, e.g.:

  python3 baseline/seed_exhibitions.py | psql -h 127.0.0.1 -p 55432 -U postgres -d artic -v ON_ERROR_STOP=1
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DATA = ROOT / ".data/artic-api-data"


def sql_quote(value: str) -> str:
    return "'" + str(value).replace("'", "''") + "'"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-dir", default=str(DEFAULT_DATA))
    args = ap.parse_args()
    data = Path(args.data_dir)
    exhibitions = data / "json/exhibitions"
    rows = []
    for p in sorted(exhibitions.glob("*.json")):
        d = json.loads(p.read_text())
        eid = int(d["id"])
        rows.append(
            "INSERT INTO exhibitions (id,datahub_id,published,title,cms_exhibition_type,toggle_autorelated,created_at,updated_at) "
            f"VALUES ({eid},'{eid}',true,{sql_quote(d.get('title') or '')},0,false,now(),now()) "
            "ON CONFLICT (id) DO UPDATE SET published=true,title=EXCLUDED.title;"
        )
    print("BEGIN;")
    print("\n".join(rows))
    print("COMMIT;")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
