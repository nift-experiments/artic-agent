# STATUS.md

Resumable migration state. Read `AGENTS.md`, `MIGRATION.md`, `HANDOVER.md` first.

## Phases

| Phase | Status | Evidence / notes |
| --- | --- | --- |
| 1 Baseline frozen | done | `investigation/BASELINE.md`, `baseline/README.md`, `evidence/baseline/`; upstream+dataset pinned and validated |
| 2 Parity contract + fixtures | done | `investigation/PARITY-CONTRACT.md`, route manifest, baseline representative fixtures, browser fixtures |
| 3 Initial Nift structure + compatibility proof | done | Nift v4.15.0 project; per-route injected data; template families verified against representative fixtures |
| 4 Shared shells/templates | done | faithful: head/header/footer/scripts/tombstone/card partials translated from Blade; agent: lean head/foot/card/item partials |
| 5 Authored content | done | deterministic full corpus 166,512 routes (140,127 artworks incl. deaccessioned; 15,317 artists; all other families); no artificial duplicates |
| 6 Source compatibility | done | README/scripts: upstream slug port, sanitised HTML, canonical redirects/rewrites, image placeholder policy, baseline adapter |
| 7 Route/content/render/browser/behaviour parity | done | `investigation/verification-report.json` (0 page issues, 0 metadata mismatches), `evidence/browser-report.json` (0 console errors), baseline parity JSON |
| 8 Incremental correctness | done | no-op/single/batch/shared-template incremental timings on a 36,385-route subset in `investigation/BENCHMARKS.md`/evidence; full-size incremental probe timeout-bounded; Nift v4.15 metadata-scan bottleneck documented; production correctness gated by full verify/maintenance checks |
| 9 Performance campaign | done | profiles + optimisations documented in `investigation/BENCHMARKS.md`; agent output/search index/templates optimised; Nift core observed unchanged |
| 10 Final parity revalidation | done | final full builds + verify.py --compare; see `verification-report.json` |
| 11 Final benchmark campaign | done | controlled Linode + local evidence in `investigation/BENCHMARKS.md`, `evidence/benchmarks/` |
| 12 Clean-checkout verification | done | fresh clone builds/verification documented in `investigation/BENCHMARKS.md` / `CLEAN-CHECKOUT.md` |
| 13 Handover / final report | done | README/HANDOVER/AGENTS/evidence + Nift Labs report `lab.nift.dev/sites/artic/` |

## Architecture and campaign evidence

- Significant retained/introduced islands and reasons: faithful retains upstream compiled CSS/JS front end (no React islands needed for static pages; original app.js supplies core behaviours + local site.js); agent uses no framework, hand-authored CSS/JS, native details elements, compact row-array indexes.
- Profiles/hotspots: data preprocessing + Nift render + search index + Nift 4.15 incremental metadata scan at 166k tracked pages; details in `BENCHMARKS.md`.
- General improvements: agent compact contexts (avg artwork context 2,845 vs 3,753 bytes), lean templates/assets, compact search index (54.5 MB vs 129.7 MB), final output 736.7 MB vs 3,117.2 MB, controlled 4-vCPU host Nift full build medians 76.8 s vs 102.5 s (workstation faster; see `BENCHMARKS.md`).
- Deliberately deferred: Nift core changes forbidden; full baseline export for private CMS routes impossible; live search/media/ticketing services absent by design.

## Current

- Checkpoint: final verification, benchmarks, maintenance experiments and publication evidence complete.
- Commit SHA: see repository HEAD (this file is updated with final checkpoint commit).
- Known blockers: none for eligible dataset-supported public scope; unavailable production services documented in `KNOWN-DIVERGENCES.md`.
- Next checkpoint: maintenance resume using README/HANDOVER commands.
