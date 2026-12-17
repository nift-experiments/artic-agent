# BASELINE.md — frozen upstream baseline

## Upstream reference

- Upstream website repository: https://github.com/art-institute-of-chicago/artic.edu
- Upstream commit SHA: `0d43699196b1bfc6cc2eec1899aae8a977013a38` (branch `develop`, version 6.63, 2026-12-16)
- Upstream data-aggregator reference: `d75fdc297bb60cf29e21065ee7a0498c3f382c20` (VERSION 1.17)
- Public dataset repository: https://github.com/art-institute-of-chicago/api-data
- Dataset commit: `f013453f9e26990f9774e4e29b18329ee6a19266` (2026-12-13), VERSION `056b459a3ed13e15563b74b359d5d8f3a52fc266`, API info version 1.16
- Dataset archive: `https://artic-api-data.s3.amazonaws.com/artic-api-data.tar.bz2`, SHA-256 `dbd50658501b2347abb28e65ba407fc8a73a037e97e772e02d71b044130e0169` (~120 MiB compressed, ~2.7 GiB extracted)
- Nift: v4.15.0 release binary (`release commit a5014e5d9e83b250fd2476fa83e423929cb34867`; Linux x86_64 SHA-256 `8feacba13c239d22b379d810fc037191c8e7b9ea6292dcd5282ca2dbe7e702fd`) — unchanged.
- Toolchain used for baseline: PHP 8.5.4, Composer 2.9.5, PostgreSQL 18.6, Node 22.22.1 / npm 9.2.0, Python 3.14.3, Ubuntu 26.04.

## Source model

- **Hybrid / rendered from a pinned public dataset.** Upstream Laravel controllers and Blade components are the behavioural reference; the public API dataset is the complete public content source available for reproduction. `scripts/prepare.py` deterministically normalises records and writes Nift-injected per-route contexts; maintained Nift templates + HTML/CSS/JS own page composition. No private Twill database, private credentials or production services are used.

## Original architecture

- Laravel 13 application with Twill 3 CMS (private PostgreSQL) for editorial content and API pseudo-models (`App\Models\Api\*`, `aic/data-hub-foundation`) for collection/API data from `api.artic.edu` (Elasticsearch-backed).
- Public routes: dynamic Laravel controllers/Blade templates (605 view files in the pinned source, atomic/molecule/organism components), plus frontend bundles compiled by Webpack/Sass (`frontend/`) from SCSS/JS/React/MUI/lib packages.
- Routes and data relationships were established from `routes/web.php`, controllers, repositories, presenters, models, views and the sitemap generator. API data comes from the dataset endpoints; content hosted only in Twill (home/landing pages, editorial blocks, forms, events/articles/etc. private fields, media) is unavailable.
- Licensing: artic.edu AGPL-3.0-or-later; data-aggregator AGPL-3.0; api-data records carry CC0/CC-BY/per-record notices (artworks: CC0 except description CC-BY 4.0; agents/galleries/exhibitions/images: CC0; places: CC-BY 4.0 + Getty ODC; web/CMS endpoints: copyright notices/noncommercial educational/fair use terms). Images are not included in the dataset.

## Complete production pipeline

1. Upstream frontend asset build (`npm ci`/`npm run build`): Sass + Webpack + SVG sprite + rev manifest. Reproduced locally in a disposable copy with pinned public style variables and documented stubs for three unavailable GitHub packages (only affecting unavailable interactive/tour pages). This is NOT full-site HTML generation.
2. Original server request path: nginx/PHP-FPM -> Laravel router/controller -> API calls (cached) + Twill PostgreSQL queries -> Blade -> HTML; CDN/edge caching; dynamic at request time.
3. Migrated production-equivalent pipeline: `scripts/fetch_data.py` (dataset acquisition/validation) -> `scripts/prepare.py` (preprocessing, sanitisation, route/context generation) -> committed static assets (`public/assets/`) -> Nift v4.15.0 page generation -> redirects/rewrites -> `scripts/build_search_index.py` (browser search index). Stages are timed separately in `generated/build-report.json`.

## Frozen reference output and baseline reproduction

- Reference baseline: original Laravel routes rendered through a deterministic local read-only dataset adapter (`baseline/api_adapter.py`) serving the pinned dataset instead of `api.artic.edu`; local PostgreSQL contains upstream schema migrations, seeded pages/hours and local exhibition rows (published=true) derived from dataset IDs. Documented local-only adaptations are in `baseline/README.md` and `baseline/patches/` (pgvector extension migration no-op, PostgreSQL 18 constraint migration compatibility, local package stubs, style variables file, local router).
- Evidence: `evidence/baseline/export-manifest.json` (260 stratified fixtures: 107 artworks incl. public-domain, deaccessioned, untitled and unicode-title records; 53 artists; 30 galleries; 15 departments; 54 exhibitions; collection shell; all HTTP 200), `evidence/baseline/parity-vs-faithful.json` and `parity-vs-agent.json`.
- Original image URLs are present only in baseline HTML (DAMS/IIIF URL template); images are not fetched. Local adapter-inclusive export: 260 routes in 22.9 s under 8 PHP workers/8 client workers with API file cache enabled; median 742.6 ms, p95 1,349 ms, ~11.4 req/s (local workstation, not production CDN latency).

## Baseline parity findings

- Both Nift migrations: 260/260 fixtures matched; 1,002 content markers checked (title/date/artist display/reference/medium/dimensions/credit/description markers for artworks; titles for artists/galleries/departments/exhibitions/collection) → **0 missing in the migrations**; 24 baseline-only marker misses are HTML break/formatting artefacts in original output (e.g., artist_display line breaks) and not missing content.
- Titles: 258/260 match; 2 intentional differences are an upstream duplicate site suffix on an artist record literally titled "The Art Institute of Chicago" and an untitled artwork (272623) where the migration uses an accessible "Untitled" title while the baseline falls back to the site title.
- Canonical paths: 260/260 match after normalising percent-encoding of Unicode paths (upstream baseline emits percent-encoded canonical URLs; migrations emit decoded canonical paths; URLs are equivalent).
- Meta descriptions: 202/260 match; 54 exhibitions differ because the original Laravel controller pulls `meta_description` from private Twill CMS rows absent from the public dataset (baseline emits empty; migrations use dataset `short_description`); the other 4 are three artworks where baseline has an empty description fallback (migration falls back to the accessible title) and one newline-vs-space formatting difference.
- Unavailable baseline functionality: Twill-only home/landing/generic pages, articles/events/highlights editorial bodies, forms/subscriptions, ticketing/e-commerce, My Museum Tour, kiosk/interactive/Mirador, OAuth/previews, AI services, full search/facets (`/search` errors in local adapter; `/collection` renders with empty aggregations; `/highlights`/`/` need private CMS rows/blocks). Full 166,512-route baseline export was not completed; harness supports full inventories, measured local throughput would be ~4 h / ~30 GB HTML, and non-API CMS routes cannot be faithfully rendered without private data. Comparisons for those families are reported unavailable.
- Reproducible host/adapter caveat: local PHP built-in server + Python adapter (8 workers) adds overhead vs production PHP-FPM/CDN; official runtime benchmarks are separate (see BENCHMARKS.md).
