# Baseline reproduction — original artic.edu Laravel website

This directory contains the deterministic local reproduction used to compare the Nift migrations against the original Laravel/Twill application. **It is not part of either migration's build path.** All upstream repositories remain unmodified; modifications below are applied only to a disposable copy of the pinned checkout.

## Pinned input

- Upstream: `https://github.com/art-institute-of-chicago/artic.edu` at `0d43699196b1bfc6cc2eec1899aae8a977013a38` (version 6.63).
- Dataset: `nift-experiments/artic` acquisition script (`scripts/fetch_data.py`) pinned to `api-data` commit `f013453f9e26990f9774e4e29b18329ee6a19266`, VERSION `056b459a3ed13e15563b74b359d5d8f3a52fc266`, archive SHA-256 `dbd50658501b2347abb28e65ba407fc8a73a037e97e772e02d71b044130e0169`.

## Environment used

Ubuntu 26.04, PHP 8.5.4, Composer 2.9.5, PostgreSQL 18.6 (local cluster on port 55432), Node 22.22.1/npm 9.2.0, Typst/Prince not required, Nift v4.15.0 release binary for the migrations.

Local PHP packages `php8.5-pgsql`, `php8.5-xml`, `php8.5-gmp` were extracted from Ubuntu packages and loaded via a wrapper (`php -d extension=...`), because the stock CLI lacked `pdo_pgsql`, `dom`, `simplexml` and `gmp`.

## Reproduction steps

Run commands from the migration repository root (`$REPO = nift-experiments/artic` or `artic-agent`) unless a step says otherwise. Use a disposable upstream copy at `/tmp/artic-baseline`; never edit the pinned upstream checkout in `artic-work/upstream/artic.edu`.

1. Check out the pinned upstream source:
   ```sh
   git clone https://github.com/art-institute-of-chicago/artic.edu.git /tmp/artic-baseline
   git -C /tmp/artic-baseline checkout 0d43699196b1bfc6cc2eec1899aae8a977013a38
   ```
2. Install PHP dependencies in `/tmp/artic-baseline` with the PHP wrapper that exposes `pdo_pgsql`, `dom`, `simplexml` and `gmp`:
   ```sh
   cd /tmp/artic-baseline
   composer install --no-interaction --prefer-dist
   php artisan package:discover
   ```
3. Apply the exact local-only adaptations from `$REPO/baseline/patches/` (all paths below are relative to `$REPO`; `$REPO` must be absolute when running from `/tmp/artic-baseline`):
   ```sh
   cp $REPO/baseline/patches/pgvector_create_vector_extension.php vendor/pgvector/pgvector/src/laravel/migrations/2022_08_03_000000_create_vector_extension.php
   cp $REPO/baseline/patches/rename_publications_migration.php database/migrations/2024_11_22_142707_rename_digital_and_printed_catalog_tables_to_publications.php
   cp $REPO/baseline/patches/env.example .env
   # Edit .env for the local PostgreSQL cluster (example uses port 55432) and run:
   php artisan key:generate --force
   php artisan config:clear
   php artisan migrate:fresh --force
   php artisan db:seed --class=PagesTableSeeder --force
   php artisan db:seed --class=HoursTableSeeder --force
   ```
   Seed the `exhibitions` table with every dataset exhibition so ExhibitionController's publication check and augmented lookup succeed:
   ```sh
   python3 $REPO/baseline/seed_exhibitions.py | psql -h 127.0.0.1 -p 55432 -U postgres -d artic -v ON_ERROR_STOP=1
   ```
   (`seed_exhibitions.py` reads `$REPO/.data/artic-api-data/json/exhibitions/`; run `scripts/fetch_data.py` first if needed.)
4. Build the original frontend assets (needed for `rev-manifest`/Twill assets) in `/tmp/artic-baseline`:
   ```sh
   cp $REPO/baseline/patches/style-variables.scss frontend/scss/setup/_styleVariables.scss
   cp $REPO/baseline/patches/package.json package.json
   cp -r $REPO/baseline/patches/stubs stubs
   npm install --ignore-scripts --no-audit --no-fund
   NODE_ENV=production STYLES_SERVICE_URL=file:///tmp/artic-baseline/frontend/scss/setup/_styleVariables.scss npm run build
   php artisan twill:build
   ```
   `baseline/patches/package.json` differs from upstream only by replacing three unavailable GitHub dependencies (`closer-look`, `digital-explorer`, `my-museum-tour`) with local `file:stubs/...` packages. `baseline/patches/stubs/` contains those minimal packages. `npm install` regenerates `package-lock.json` for the stubbed tree. The style-variable file is pinned from `https://styles-data.artic.edu/storage/variables.scss` (SHA-256 `7725a075920957bd1b84ea7d3b1b4967382b8fa4d8b98cbf5546b6305ebd47a3`).
5. Start the deterministic local dataset adapter (Python stdlib HTTP server, no production API calls; builds ~140,127-record index in ~13 s):
   ```sh
   python3 baseline/api_adapter.py --port 18082
   ```
   It serves `/api/v1/{resource}/{id}`, list/id queries and artwork search filters from `.data/artic-api-data`; set `ARTIC_DATA_DIR` if the dataset lives elsewhere. It requires no production credentials.
6. Start Laravel with the router adapter (sets `HTTP_HOST=www.artic.edu`; serves clean paths):
   ```sh
   cp $REPO/baseline/patches/router.php /tmp/artic-baseline/router.php
   cd /tmp/artic-baseline
   PHP_CLI_SERVER_WORKERS=8 php -S 127.0.0.1:18083 -t public router.php
   ```
   `router.php` locates `public/index.php` via `LARAVEL_PUBLIC` or the standard `laravel/public`/`public` locations.
7. Export and compare the committed 260-route fixture set (route list committed at `baseline/representative-routes.jsonl`; baseline HTML fixtures themselves are not committed):
   ```sh
   cd $REPO
   python3 baseline/export_baseline.py --base-url http://127.0.0.1:18083      --routes-file baseline/representative-routes.jsonl      --families artworks,artists,galleries,departments,exhibitions,collection      --limit-per-family 0 --save-html --workers 8 --out-dir /tmp/artic-baseline-export
   python3 baseline/compare_baseline.py --manifest /tmp/artic-baseline-export/export-manifest.json      --baseline-html /tmp/artic-baseline-export --migration-root . --out investigation/baseline-parity.json
   ```
   The committed `evidence/baseline/export-manifest.json` records SHA-256 hashes and response metadata for the 260-route run; regenerate it with the same command to compare independently. `evidence/baseline/parity-vs-*.json` can be regenerated from that run with `compare_baseline.py` and the built migration HTML in `public/`.

## What the original app does and what is unavailable locally

- Normal production architecture: Laravel request -> route/controller -> Twill Eloquent CMS content from private PostgreSQL + API-backed pseudo-models calling `api.artic.edu` (Elasticsearch-backed) -> Blade templates -> HTML; frontend Webpack/Sass/React bundles are built separately. Assets compilation is **not** full-site HTML generation; Laravel renders every page dynamically at request time (with API/file cache layers and CDN).
- Reproduced locally: API-model-backed detail routes for **artworks** (including deaccessioned and untitled records), **artists**, **galleries**, **departments**, **exhibitions**, and the `/collection` listing shell/API search path. Representative export: 260 stratified routes (107 artworks, 53 artists, 30 galleries, 15 departments, 54 exhibitions, 1 collection), all HTTP 200, 22.9 s wall, 11.4 req/s, median 743 ms under 8 workers/12 concurrent client requests with API cache enabled (evidence `evidence/baseline/export-manifest.json`). This is local adapter-inclusive latency, not production CDN latency.
- Cannot be reproduced faithfully from public data: landing/home and generic CMS pages, Twill editorial blocks for articles/events/highlights/publications, forms/email subscriptions, ticketing/e-commerce links, My Museum Tour builder/PDF/QR, kiosks/Mirador/interactive features, OAuth/preview, private images, AI embedding/nearest-neighbor services, and full Elasticsearch aggregation/facet behavior (`/search` fails in the local adapter due missing aggregation contract; `/highlights` and `/` fail because private CMS rows/blocks are absent). `/collection` renders with empty aggregations/filters. These comparisons are reported as unavailable rather than invented.
- Representative baseline content parity against both Nift migrations: see `investigation/BASELINE.md`; 1002 expected content markers checked across 260 fixtures, 0 missing in the sampled pages after fixes (the remaining differences are metadata fallbacks/suffix/baseline-only image URLs and the 272623 route naming fix recorded in the final verification evidence).
- Full 166,512-route baseline export was not completed: the measured local harness throughput (≈11.4 req/s under the local PHP server + adapter with concurrent fixtures) would take roughly 4 hours and ~30 GB if saving HTML; more importantly ~30k non-API CMS/content routes cannot be rendered faithfully without the private Twill database. The harness supports the complete route inventory by passing `--families` / a full routes file, and reports any unsupported/failed routes rather than fabricating output.

## Files

- `api_adapter.py` — deterministic read-only API replacement backed by the pinned dataset.
- `export_baseline.py` — configurable baseline export/measurement harness.
- `compare_baseline.py` — baseline vs Nift content/metadata marker comparison.
- `seed_exhibitions.py` — emits idempotent SQL for all dataset exhibition IDs.
- `representative-routes.jsonl` — committed 260-route stratified baseline fixture list.
- `patches/` — exact local-only source adaptations, `package.json` stub override, `patches/stubs/` packages, `env.example`, router and style variables.
- `../evidence/baseline/` — representative export manifest (with SHA-256 content hashes) and parity JSON.
