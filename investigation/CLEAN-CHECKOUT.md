# Clean-checkout verification

Final clean clones (from local repository commits prior to publication) were verified in a disposable directory outside the repositories:

| Migration | Fetch/validate pinned dataset | Full build (`scripts/build.py --cold`) | Verification sample | HTML pages | Notes |
| --- | ---: | ---: | --- | ---: | --- |
| `artic` | 74.77 s (extract from pinned 120 MiB archive; no network download needed for this run) | 74.03 s (prepare + Nift full build + redirects + search indexes) | 301 routes, 0 issues, 0 missing | 166,512 | Only `investigation/route-inventory-summary.json` (timing fields) differed from Git after build; no untracked state required |
| `artic-agent` | 75.56 s | 66.00 s | 301 routes, 0 issues, 0 missing | 166,512 | Same timing-only summary diff; no untracked state required |

Environment: local workstation (Ubuntu 26.04, Python 3.14.3, Nift v4.15.0 release binary). The dataset archive was supplied via `python3 scripts/fetch_data.py --archive <pinned archive>` so the test validates extraction, hash/VERSION/count validation and build without relying on pre-existing `.data`, `generated/`, `content/` or output state. No absolute developer-machine paths are required; `.data/` and generated output are gitignored and recreated. Normal fresh-machine reproduction uses `python3 scripts/fetch_data.py` to download the same pinned archive from S3.

Commands:

```sh
git clone <repo> clean && cd clean
python3 scripts/fetch_data.py            # or --archive /path/to/pinned-artic-api-data.tar.bz2
NIFT_BIN=/path/to/nift-4.15.0 python3 scripts/build.py --cold
python3 scripts/verify.py --sample 300
```

Known non-source change: `scripts/prepare.py` writes measured timing fields (`prepared_seconds`, etc.) into `investigation/route-inventory-summary.json`; this makes that committed evidence file appear modified after a local rebuild though route/content counts are unchanged. This is derived evidence, not application state.
