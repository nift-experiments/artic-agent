# Upstream frontend assets (reference only)

This agent migration does **not** use the compiled upstream frontend assets or any Node/Webpack build. Its `public/assets/agent.css` (~5.7 KB) and `agent.js` (~17 KB) are hand-authored and AGPL-3.0-or-later. The faithful migration's documentation is retained here for comparison provenance:

# Faithful frontend asset provenance

`artic` preserves the original website's compiled frontend engineering investment where the public source and licences permit. Compiled assets are committed under `public/assets/` so building the migrated site needs only Python stdlib + Nift v4.15.0 (no Node runtime).

## Source and build

- Upstream source: `art-institute-of-chicago/artic.edu` @ `0d43699196b1bfc6cc2eec1899aae8a977013a38` (`frontend/`, `webpack.config.js`, `package.json`, `package-lock.json`).
- Style variables: `https://styles-data.artic.edu/storage/variables.scss` → `frontend/scss/setup/_styleVariables.scss`; SHA-256 `7725a075920957bd1b84ea7d3b1b4967382b8fa4d8b98cbf5546b6305ebd47a3` (15,679 bytes; pinned copy in `baseline/patches/style-variables.scss`).
- Node 22.22.1, npm 9.2.0 (upstream requires Node ≥22; npm ≥11 warning only).
- Three GitHub-only dependencies could not be installed from their declared npm sources during reproduction:
  - `closer-look` → `github:art-institute-of-chicago/digital-labels-ui#semver:^2.0.0` returned 404 (repository unavailable).
  - `digital-explorer` and `my-museum-tour` repositories exist but their npm git installs expect absent `.yalc/*/package.json` artifacts; minimal local stubs were substituted.
  These components are only used by interactive-feature/museum-tour routes which require unavailable private Twill content. Their absence does not affect the public route families migrated here.
- Commands on a disposable upstream copy:
  ```sh
  cp baseline/patches/style-variables.scss frontend/scss/setup/_styleVariables.scss
  # apply package.json/lock stubs from baseline/patches/stubs (see baseline/README.md)
  npm install --ignore-scripts --no-audit --no-fund
  NODE_ENV=production STYLES_SERVICE_URL=file:///abs/path/style-variables.scss npm run build
  ```
- Build outputs used here: `public/dist/styles/app-97ae13806e3f1182f756.css` → `public/assets/app.css`; `print-44f2145e997f5d363c89.css` → `print.css`; `scripts/app-21c45eead90c1076e454.js` → `app.js`; `icons/icons-855ce8653d0d21aa.svg` → `icons.svg`; upstream `aic-favicon-d6b30fcfcec59c0a7126.svg` → `favicon.svg`.
- No source maps are committed. Upstream LICENSE/NOTICE apply (AGPL-3.0-or-later); third-party bundled library licences remain in the compiled assets/package lock.

## Local migration layer

- `site-overrides.css` — responsive shell/layout overrides layered after upstream `app.css` for the simplified static header/footer, grid/cards, tombstone, collection controls and focus/accessibility states.
- `site.js` — accessible tombstone tab switching, local collection filtering/pagination over `/search-data/artworks.json`, local unified search over `/search-data/*.json`, events text filter. No external requests.
- Upstream `app.js` is retained for original behaviours on migrated markup; the static experiment sets `window.A17` browser metadata and a non-sensitive `XSRF-TOKEN` cookie so the original CSRF refresh call short-circuits instead of hitting a non-existent dynamic endpoint. No forms requiring CSRF exist in the static output.
- Original fonts use the upstream licensed cloud font stylesheet/fallbacks in `app.css`; the cloud font link is not bundled; Linux/macOS fallbacks are specified in `site-overrides.css`. No font binaries are redistributed.

## Agent migration

`artic-agent` uses none of these assets; its `public/assets/agent.css` and `agent.js` are hand-authored (~5.7 KB + ~17 KB) under AGPL-3.0-or-later.
