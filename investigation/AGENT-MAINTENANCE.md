# Agent maintenance experiments

Five equivalent tasks were performed against the original Laravel baseline (disposable reproduction copy) and disposable git worktrees of `artic` and `artic-agent`. Detailed per-task numbers are in `evidence/maintenance/results.json`; patches for the Nift tasks are in `evidence/maintenance/m1-m2-m5-*.patch`.

| Task | Faithful `artic` | Agent `artic-agent` | Original Laravel |
| --- | --- | --- | --- |
| M1 Add artwork Begin/End date metadata | 1 file, +4 lines; prepare 32.7s + build 20.1s; 0 regressions | 1 file, +4 lines; prepare 32.0s + build 13.4s; 0 regressions | 1 presenter file; curl 0.57s; 0 regressions |
| M2 Shared footer snapshot note | 1 template +1 line; build 19.9s; 0 regressions | 1 template +1 line; build 13.6s; 0 regressions | 1 footer template; curl 0.58s; 0 regressions |
| M3 Dataset update (artwork 11 date) | prepare 27.6s + index 3.4s + build 20.9s; only 1 artwork page + index changed; 0 regressions | prepare 28.0s + index 2.0s + build 13.4s; only 1 page + index changed; 0 regressions | live curl reflects dataset file immediately (0.57s); no build |
| M4 Fix injected broken footer link | detected `/legl` in 200-page sample (400 occurrences), fix build 21.1s, verify 0 broken | detected `/legl` (400 occurrences), fix build 14.0s, verify 0 broken | injected `/defect` detected by curl/grep; restored in 0.10s |
| M5 New classification route family (986 pages → 167,498 total) | prepare 28.0s + build 20.8s; route/page checks pass; 0 regressions | prepare 28.8s + build 15.4s; whitelist update; 0 regressions | new route+controller+Blade view; curl 0.32s; 200 + 24 artwork links |

## Notes and limits

- All tasks succeeded on the first attempt with no regressions detected. Timings are session wall-clock and measured commands; token consumption is not exposed by the harness and is not fabricated.
- Nift full rebuilds (`nift build --all`) were used after shared/data changes because Nift v4.15 incremental metadata scanning at 166k tracked pages is disproportionately slow (see BENCHMARKS.md). This is real architectural friction, not a benchmark shortcut.
- The faithful and agent repositories share one obvious preprocessing registry (`scripts/prepare.py`) and clear per-family templates; the agent version required a small explicit allow-set update for new context fields/index specs, but rebuilt faster and had much smaller output.
- Laravel is fastest for a small live-source edit on a running server because it renders dynamically with no generation step, but it depends on private CMS/API/runtime infrastructure, has no static parity verifier, and adding a public route requires route/controller/view edits plus deployment/cache considerations. Tasks 4 and 5 showed the value of explicit route/content verification in both Nift implementations.
- Tasks were executed by the campaign AI agent (same model running the migration), not a controlled independent cohort; results are qualitative observations plus measured wall/command costs, not a statistically powered productivity study. New search-filter and cross-linking tasks from the prompt were not separately attempted.
