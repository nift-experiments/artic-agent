# Route inventory summary

Authoritative generated evidence: `investigation/route-inventory-summary.json` (committed), `generated/routes.jsonl`, `generated/redirects.json`, `generated/rewrites.json` (regenerated from the pinned dataset).

## Source records vs eligible records vs routes

- Dataset records scanned (full pinned snapshot): artworks 140,127; agents 17,017 (15,317 referenced by artworks); exhibitions 6,267; events 2,941; galleries 179; articles 590; highlights 52; press releases 400; printed publications 219; digital publications 23; digital publication articles 42 (30 standalone routes + 12 section-anchor records inside `/content` pages); educator resources 68; generic pages 217; category-terms 11,098 (15 active top-level curatorial departments referenced by artworks).
- Eligible public canonical routes: **166,512** HTML pages (see README table), including 140,127 artwork detail routes (133,418 non-deaccessioned + 6,709 deaccessioned fallback pages), 15,317 artists, 6,267 exhibitions, 179 galleries, 15 departments, content families, home/collection/search/legal and 19 CMS-only nav placeholders. No artificial duplicate routes.
- Redirects: **165,536** canonical slugless 301s (+ four fixed upstream aliases included in that count); overlong-path rewrites: **465**.
- Assets: faithful 8 committed public assets (1.2 MB CSS + 525 KB upstream JS + Webpack third-party notices + icons/favicon/print/site overrides/site JS); agent 3 assets (5.7 KB CSS, 17 KB JS, favicon). Total generated HTML files: 166,512 each; generated output bytes: faithful **3,117,205,743**; agent **736,718,311** (ephemeral local build reports; recreate with scripts/build.py).
- Excluded/unavailable: Twill-only CMS/editorial content, dynamic forms/tickets/tours/kiosk/Mirador/OAuth/previews/AI/live API search facets, restricted imagery, downloadable media/binaries. Counted CMS-only placeholders: 19; all other unavailable features are not represented as artificial pages.

## Route families (exact)

artworks 140,127; artists 15,317; exhibitions detail 6,267 + listings 3; events 2,941 + listing 1; article 590 + listing 1; press_release 400 + listings 2; printed_publication 219 + listing 1; generic_page 217; galleries 179; educator_resource 68 + listing 1; highlight 52 + listing 1; digital_publication* 77; departments 15; search 11; collection/home/legal 3; unavailable 19. Sum = 166,512. Both migrations have identical inventories.
