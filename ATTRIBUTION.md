# NOTICE and attribution

This repository is an unofficial Nift Labs engineering experiment. It is not affiliated with, sponsored by, or endorsed by the Art Institute of Chicago. "Art Institute of Chicago" and related names/marks are used only for attribution and identification.

## Upstream website source

- Repository: https://github.com/art-institute-of-chicago/artic.edu
- Pinned commit: 0d43699196b1bfc6cc2eec1899aae8a977013a38 (branch develop, version 6.63, 2026-12-16)
- Licence: GNU Affero General Public License v3.0 or later (AGPL-3.0-or-later), see LICENSE.
- Original architecture: Laravel 13 + Twill 3 CMS + PostgreSQL + API-backed pseudo-models consuming https://api.artic.edu, with a Webpack/Sass/React/MUI frontend.
- This migration is a derivative work distributed under AGPL-3.0-or-later. Copyright and licence notices from upstream are retained.

## Public dataset

- Repository: https://github.com/art-institute-of-chicago/api-data
- Pinned commit: f013453f9e26990f9774e4e29b18329ee6a19266 (2026-12-13)
- Dataset VERSION: 056b459a3ed13e15563b74b359d5d8f3a52fc266
- Archive: https://artic-api-data.s3.amazonaws.com/artic-api-data.tar.bz2
- Archive SHA-256: dbd50658501b2347abb28e65ba407fc8a73a037e97e772e02d71b044130e0169
- API info versions: 1.16
- Licences vary by endpoint and are preserved per record in `license_text` / `license_links`:
  - artworks: metadata CC0 1.0 except the `description` field (CC-BY 4.0) and artic.edu terms.
  - agents, galleries, exhibitions, images and many collection endpoints: CC0 1.0 and artic.edu terms.
  - places: CC-BY 4.0 including Getty Thesaurus of Geographic Names (ODC Attribution).
  - web/CMS-derived endpoints (articles, events, generic-pages, press-releases, digital publications, printed publications, educator resources, highlights): may be protected by copyright/third-party restrictions; used here for noncommercial educational/experimental purposes with notices and attribution retained, as stated in each record. See https://www.artic.edu/terms.
- Reference data aggregator: https://github.com/art-institute-of-chicago/data-aggregator commit d75fdc297bb60cf29e21065ee7a0498c3f382c20 (VERSION 1.17, AGPL-3.0).

## Images, media and trademarks

No image binary, audio, video, downloadable publication file or other media is included in the dataset or redistributed by these migrations. The museum image host also rejects cross-origin bot requests. All image slots therefore use neutral placeholders; rights-restricted imagery is intentionally never reproduced. Public-domain status is preserved as metadata (`is_public_domain`, copyright/credit fields). Names, titles, credit lines and collection metadata are retained with per-record licence notices and the `/legal` attribution page.

## Frontend assets

- `artic`: `public/assets/app.css`, `print.css`, `app.js`, `icons.svg` are compiled from the pinned upstream frontend sources (AGPL-3.0-or-later). See `docs/ASSETS.md` for exact build provenance, style-variable hash and the local stubs needed for three GitHub-only packages unavailable during reproduction. Third-party libraries bundled by upstream retain their own licences (see comments in the compiled assets and upstream package-lock.json). `site.js`, `site-overrides.css` and this repository's migration code are AGPL-3.0-or-later.
- `artic-agent`: all CSS/JS in `public/assets/` is hand-authored for this experiment under AGPL-3.0-or-later; no upstream frontend source/bundle is retained.

## Nift

Nift v4.15.0 (release commit a5014e5d9e83b250fd2476fa83e423929cb34867; Linux binary SHA-256 8feacba13c239d22b379d810fc037191c8e7b9ea6292dcd5282ca2dbe7e702fd) is used unchanged. Nift itself is MIT-licensed; see https://github.com/nift-dev/nift.

## Endpoint licence notes

See `investigation/EXTERNAL-INPUTS.md` and the generated `/legal` page. Individual page footers include the record's `license_text`. The dataset README notes that images are not part of the dataset and that content may have different licensing terms.
