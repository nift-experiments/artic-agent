# PARITY-CONTRACT.md

What parity means for this migration and how it is verified.

- [x] **Route parity** — exact canonical route set generated deterministically from the pinned dataset (`generated/routes.jsonl`), with stored long-path rewrites (`generated/rewrites.json`) and 301 redirects (`generated/redirects.json`). Command: `python3 scripts/verify.py --compare ../artic` / `../artic-agent`. Result: 166,512 routes identical; 0 missing/extra; 165,536 redirects identical; 465 rewrites identical.
- [x] **Generated-file parity** — every canonical route maps to a generated HTML file (name set identical across both migrations); assets/search indexes/redirects checked separately. Command: verify.py (also checks asset references resolve).
- [x] **Content parity** — all 166,512 pages checked for `<title>`, canonical path, meta description, single `<h1>`, visible title and key content markers from prepared source context (reference number, description text, artist/artwork/listing markers, body text, tombstone keys). Cross-migration metadata equality across all 166,512 routes: 0 mismatches. Baseline representative parity: 0 missing content markers in migrations across 1,002 markers/260 fixtures.
- [x] **Browser/visual parity** — representative pages at 1440×900 and 390×844: home, artwork, artist, collection, search, exhibition; zero horizontal overflow; zero console errors; `evidence/browser-report.json` and `evidence/screenshots/`. Faithful retains upstream compiled CSS/JS + Blade-derived structure; agent intentionally uses a lean hand-authored presentation with the same information architecture, typography/colour identity and functionality (no pixel-identical requirement for Experiment B).
- [x] **Runtime/interactive behaviour** — artwork tombstone disclosure/tabs, collection search/filter/sort/pagination over local index, unified record search, events text filter, responsive navigation; tested by `scripts/browser_check.mjs` (reference queries: "Seurat" returns 36 records and 14 collection artworks identically in both; pagination/API-free local indexes). Unavailable private-service dynamic features are documented in KNOWN-DIVERGENCES.md.
- [x] **Keyboard/accessibility behaviour** — semantic landmarks, skip link, single h1, labelled form controls, focus-visible styles, native details for agent disclosure, ARIA tabs with arrow-key support in faithful, responsive viewport meta, alt/placeholder text; representative browser checks and DOM structure checks (all 166,512 pages check lang/viewport/h1/title). No automated WCAG audit claims beyond these checks.
- [x] **Redirects** — canonical slugless → canonical 301s for all detail families (165,536) + fixed upstream aliases; arbitrary wrong-slug canonical redirects cannot be enumerated statically and are documented.
- [x] **Search/indexing** — local static indexes for 166,251 records in 10 families; both migrations return identical record sets for representative queries; agent compact row-array format capture 54.5 MB vs faithful object format 129.7 MB; no live API calls.
- [x] **Downloads/exports** — not applicable/unavailable (dataset has no downloadable publication binaries; original PDF/ticketing/export features excluded and documented).

Equality rule per item:
- Routes/redirects/rewrites: exact set/map equality.
- Metadata: exact string equality for title/canonical path/description across all 166,512 routes.
- Content: semantic/marker presence; differing boilerplate/labels allowed by design differences; source contexts identical and derived from the same pinned dataset.
- Browser: behavioural/structural checks + representative screenshots; not a full pixel-diff certification.
- Allowed divergences: see `KNOWN-DIVERGENCES.md`.
- Reference used: pinned dataset + original Laravel baseline reproduction (`baseline/README.md`, `evidence/baseline/`) and the companion Nift migration (not self-comparison).
