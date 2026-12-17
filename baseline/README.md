# Baseline reproduction — original artic.edu Laravel website

This directory contains the deterministic local reproduction used to compare the Nift migrations against the original Laravel/Twill application. **It is not part of either migration's build path.** All upstream repositories remain unmodified; modifications below are applied only to a disposable copy of the pinned checkout.

## Pinned input

- Upstream: `https://github.com/art-institute-of-chicago/artic.edu` at `0d43699196b1bfc6cc2eec1899aae8a977013a38` (version 6.63).
- Dataset: `nift-experiments/artic` acquisition script (`scripts/fetch_data.py`) pinned to `api-data` commit `f013453f9e26990f9774e4e29b18329ee6a19266`, VERSION `056b459a3ed13e15563b74b359d5d8f3a52fc266`, archive SHA-256 `dbd50658501b2347abb28e65ba407fc8a73a037e97e772e02d71b044130e0169`.

## Environment used

Ubuntu 26.04, PHP 8.5.4, Composer 2.9.5, PostgreSQL 18.6 (local cluster on port 55432), Node 22.22.1/npm 9.2.0, Typst/Prince not required, Nift v4.15.0 release binary for the migrations.

Local PHP packages `php8.5-pgsql`, `php8.5-xml`, `php8.5-gmp` were extracted from Ubuntu packages and loaded via a wrapper (`php -d extension=...`), because the stock CLI lacked `pdo_pgsql`, `dom`, `simplexml` and `gmp`.

## Reproduction steps

1. Copy the pinned upstream checkout to a disposable baseline directory (do not modify the upstream clone/repository).
2. Install PHP dependencies: `composer install --no-interaction --prefer-dist` (run through the PHP wrapper so extensions are visible; then `php artisan package:discover`).
3. Apply documented local-only adaptations:
   - `patches/pgvector_create_vector_extension.php` — no-op the pgvector `CREATE EXTENSION vector` migration (server extension not installed; embeddings are not used for public page rendering). Place over `vendor/pgvector/pgvector/src/laravel/migrations/2022_08_03_000000_create_vector_extension.php`.
   - `patches/rename_publications_migration.php` — PostgreSQL 18 compatibility: do not attempt to drop NOT NULL constraints exposed as `pg_constraint` type `n` during the publication table rename; drop sequence defaults only. Place over `database/migrations/2024_11_22_142707_rename_digital_and_printed_catalog_tables_to_publications.php`.
   - Copy `patches/env.example` to `.env` and adjust DB host/port; run `php artisan config:clear` and `php artisan migrate:fresh --force`. Seed the local pages/hours and create local `exhibitions` rows with `published=true` for every dataset exhibition ID (id = datahub_id, title from dataset) so ExhibitionController's publication check and augmented model lookup work. SQL/process: `psql ... -c "INSERT INTO exhibitions (...)"` per dataset record (see evidence), or a short equivalent artisan command.
   - Frontend asset build (needed for `rev-manifest`/Twill assets): obtain the public style-variable file `https://styles-data.artic.edu/storage/variables.scss` (SHA-256 `7725a075920957bd1b84ea7d3b1b4967382b8fa4d8b98cbf5546b6305ebd47a3`), copy to `frontend/scss/setup/_styleVariables.scss`, and replace the three GitHub package dependencies in the disposable `package.json`/lock with the minimal local stubs in `patches/stubs/`:
     - `closer-look` (`digital-labels-ui` repository returns 404)
     - `digital-explorer` (repository uses an absent `.yalc` build layout for npm git installs; stubbed)
     - `my-museum-tour` (same yalc layout; stubbed)
     These components are only used on interactive-feature/museum-tour pages that are unavailable in the public dataset and are not part of the tested baseline route families. The stubs do not affect artwork/artist/gallery/department/exhibition/collection rendering. Run `npm install --ignore-scripts`, `npm run build`.
   - Run `php artisan twill:build` to publish Twill's admin manifest (required by error/partial rendering even for public pages) and seed `PagesTableSeeder`/`HoursTableSeeder`.
4. Start the deterministic local dataset adapter (Python stdlib HTTP server, no production API calls):
   ```sh
   python3 baseline/api_adapter.py --port 18082
   ```
   It serves the pinned JSON records for `/api/v1/{resource}/{id}`, list/id queries, artwork search filters used by artist/gallery/department pages, and generic empty responses for unavailable search/media endpoints. It builds a 140,127-record artwork index in ~13 seconds and uses ~500 MB RAM. The `api_adapter.py` expects the extracted dataset at `.data/artic-api-data` (adjust `ARTIC_DATA_DIR`/paths in the script as needed).
5. Start the Laravel app with the router adapter (sets `HTTP_HOST=www.artic.edu` so the upstream `allowed_domains` route group matches with no port; serves clean paths):
   ```sh
   PHP_CLI_SERVER_WORKERS=8 php -S 127.0.0.1:18083 -t laravel/public baseline/patches/router.php
   ```
6. Export and compare representative fixtures:
   ```sh
   python3 baseline/export_baseline.py --routes-file ../generated/routes.jsonl \
     --families artworks,artists,galleries,departments,exhibitions,collection \
     --limit-per-family 2 --save-html --workers 4 --out-dir exports/test
   python3 baseline/compare_baseline.py --manifest exports/.../export-manifest.json \
     --baseline-html exports/... --migration-root . --out investigation/baseline-parity.json
   ```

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
- `patches/` — exact local-only source/stub adaptations and router.
- `../evidence/baseline/` — representative export manifest and parity JSON.
