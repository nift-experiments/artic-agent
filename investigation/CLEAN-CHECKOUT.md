# Clean-checkout verification

Final clean clones from the committed repositories were verified outside the working trees using the pinned Nift v4.15.0 binary and the local copy of the pinned dataset archive (same SHA-256 that `fetch_data.py` downloads from S3). Environment: Ubuntu 26.04, Python 3.14.4, Nift v4.15.0 release binary.

| Migration | Commit | Fetch + validate pinned archive | Full build (`scripts/build.py --cold`) | Verification sample | HTML pages | Git status after build |
| --- | --- | ---: | ---: | --- | ---: | --- |
| `artic` | `ad15d8f` | 71.66 s | 81.43 s (prepare + `nift build --all` + redirects + search indexes) | 301 routes, 0 missing, 0 issues | 166,512 | clean |
| `artic-agent` | `2504eae` | 73.50 s | 63.64 s (prepare + `nift build --all` + redirects + compact search indexes) | 301 routes, 0 missing, 0 issues | 166,512 | clean |

Commands:

```sh
git clone <repo> clean && cd clean
python3 scripts/fetch_data.py --archive /path/to/pinned-artic-api-data.tar.bz2
NIFT_BIN=/path/to/nift-4.15.0 python3 scripts/build.py --cold
python3 scripts/verify.py --sample 300
git status --short   # empty
```

The dataset validator checks archive SHA-256, extracted VERSION, dataset commit, endpoint record counts and writes `provenance.json` plus `.validated`; `build.py` reruns validation if either marker is missing. Generated output, extracted data and route contexts are gitignored. `prepare.py` now writes only deterministic counts/provenance into `investigation/route-inventory-summary.json` (timings stay in ephemeral `generated/build-report.json`), so a full cold build leaves the working tree clean. Full official verification (166,512 routes) is recorded in `investigation/verification-report.json`; the clean-clone check above used the documented 300-route stride sample.
