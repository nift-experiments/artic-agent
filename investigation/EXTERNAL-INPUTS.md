# EXTERNAL-INPUTS.md

| Input | Source | Version/revision | Captured hash | Date | Deterministic | Moves w/o Git | Creds | Cache boundary | Freeze |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Upstream website source | https://github.com/art-institute-of-chicago/artic.edu | develop commit `0d43699196b1bfc6cc2eec1899aae8a977013a38` (v6.63) | git tree | 2026-12-16 | yes | no (pinned) | no | local clone | yes |
| Public dataset repo | https://github.com/art-institute-of-chicago/api-data | commit `f013453f9e26990f9774e4e29b18329ee6a19266`, VERSION `056b459a3ed13e15563b74b359d5d8f3a52fc266` | archive SHA-256 `dbd50658501b2347abb28e65ba407fc8a73a037e97e772e02d71b044130e0169` | 2026-12-13 | yes | no (pinned) | no | `.data/` (gitignored) | yes |
| Full dataset archive | https://artic-api-data.s3.amazonaws.com/artic-api-data.tar.bz2 | same revision (contains pinned .git + VERSION) | `dbd50658…e0169`; counts validated per endpoint | captured 2026-12-18 | yes | yes (URL could be refreshed) | no | `.data/artic-api-data.tar.bz2` | yes via SHA + VERSION + commit + counts |
| Data aggregator reference | https://github.com/art-institute-of-chicago/data-aggregator | commit `d75fdc297bb60cf29e21065ee7a0498c3f382c20` (v1.17) | git tree | 2026-12-14 | yes | no | no | local clone | yes |
| Nift binary | Nift v4.15.0 release | release commit `a5014e5d…`, Linux x86_64 binary | SHA-256 `8feacba13c239d22b379d810fc037191c8e7b9ea6292dcd5282ca2dbe7e702fd` | 2026-12-17 | yes | no | no | release archive | yes |
| Public style variables (faithful assets/baseline) | https://styles-data.artic.edu/storage/variables.scss | captured 2026-12-18 | SHA-256 `7725a075920957bd1b84ea7d3b1b4967382b8fa4d8b98cbf5546b6305ebd47a3` (15,679 bytes) | 2026-12-18 | yes | yes | no | `baseline/patches/style-variables.scss` | yes |
| npm packages (baseline/faithful asset build) | npm registry + GitHub packages | upstream `package-lock.json` pins; 3 GitHub packages stubbed because repository missing/yalc layout absent | `baseline/patches/stubs/` | 2026-12-18 | bounded | yes | no | disposable baseline node_modules | stubs documented; compiled faithful assets committed |
| Museum IIIF/imgix images | https://www.artic.edu/iiif/2/... | not downloaded | n/a | n/a | no | yes | no | none | not used: no image redistribution; placeholders only |
| Baseline PHP/Composer dependencies | composer.lock upstream + packagist | locks committed; `aic/data-hub-foundation` v6.15, Laravel 13.39.0, Twill 3 | composer.lock | 2026-12-18 | yes | yes | no | disposable baseline vendor | baseline only |
| Twill CMS database content | private production PostgreSQL (unavailable) | unknown/private | n/a | n/a | no | yes | yes (unavailable) | none | cannot freeze; pages depending on it marked unavailable |
| Production API / Elasticsearch / AI endpoints | https://api.artic.edu, private services | not queried for migration | n/a | n/a | no | yes | partial | none | replaced by pinned dataset/local adapter |
| Baseline public CSS/JS dependencies | npm/upstream | compiled from pinned source | committed in `artic/public/assets/` | 2026-12-18 | bounded | no | no | committed assets | yes (hashes in ASSETS.md) |

## Notes

- Upstream dataset README warns the S3 archive is refreshed monthly; SHA-256 + embedded commit + VERSION + per-endpoint counts guarantee the pinned revision.
- Browser search indexes are derived deterministically from the pinned dataset and generated at build time; not external inputs.
- No production API scraping, private systems, restricted images or credentials were used.
