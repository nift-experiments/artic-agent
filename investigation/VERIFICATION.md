# Functional verification report

Command: `python3 scripts/verify.py --compare ../artic` (or `../artic-agent` from `artic`).

Final accepted run (see `investigation/verification-report.json` in both repositories):

- Routes checked: **166,512 / 166,512**; missing pages: **0**.
- Pages with issues (title, canonical, description, h1 count, lang, viewport, unresolved Nift syntax, source content markers): **0**.
- Average HTML size: faithful **17,857.6 bytes**; agent **3,995.4 bytes** (measured across all routes by the same verifier; faithful includes original compiled shell/nav/tombstone markup; agent compact semantic markup).
- Route sets, tracked name sets: **identical**; redirects (165,536): identical; rewrites (465): identical.
- Metadata comparison across all 166,512 routes (`title`, canonical path, meta description): **0 mismatches**.
- Internal link sample: 1,207 pages / 82,473 links checked; **8 unique unresolved targets**, all inside dataset `events` copy (inherited legacy CMS links such as `/calendar`, `/access`, `/sites/default/files/...`), none template-generated. See KNOWN-DIVERGENCES D13.
- Baseline representative comparison: 260 fixtures, 1,002 content markers checked → **0 missing markers in both migrations**; alternate source family metadata divergences documented (exhibition private CMS descriptions etc.). See evidence/baseline.
- Browser checks (`scripts/browser_check.mjs`, Chromium via Playwright): faithful + agent both 0 console errors/page errors/request failures; artwork pages 200 with title/h1/canonical/tombstone metadata and placeholder; artist pages 24 related cards; collection query `Seurat` → 14 artworks, same first result, local static index; unified search `Seurat` → 36 records, page 1 of 2, identical counts; exhibitions listing 120 cards; mobile viewport 390 px width no horizontal overflow; legal page 200. Evidence `evidence/browser-report.json`.
- Visual checks: representative screenshots at 1440×900 and 390×844 in `evidence/screenshots/` (local capture; inspected); no image hotlinks; responsive; faithful reuses AIC design system classes/compiled assets and agent uses lean AIC-inspired editorial layout with equivalent information architecture.

## Not claimed

- No exhaustive WCAG certification or pixel-by-pixel visual equivalence between original production and static migrations (images intentionally unavailable; private CMS layouts unavailable).
- No verification of unavailable dynamic services (forms, tickets, tours, kiosk, live search facets, restricted media).
- Full 166,512-route baseline Laravel export was not completed; baseline evidence is representative (260 fixtures) and harness supports full inventory (see baseline/README.md).
- Incremental build measurements reflect Nift core metadata behaviour at 166k tracked pages (see BENCHMARKS.md).
