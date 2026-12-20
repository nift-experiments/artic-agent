# Benchmarks and maintenance evidence

All numbers below come from committed JSON under `evidence/benchmarks/` (including the sanitized `host-lifecycle.json` record); the reproduction scripts are under `benchmarks/`. The controlled host was one on-demand Linode **g6-standard-4** (`us-east`, 4 vCPU AMD EPYC 7713, 8 GiB RAM, Ubuntu 26.04.1 LTS, kernel 7.0.0-48-generic), instance `113977052`, created for the campaign and deleted after evidence capture (2.92 h, list price US$0.072/h ≈ US$0.21; account unbilled balance moved US$10.48 → US$10.70; deletion confirmed by HTTP 404 and an empty instance list). No other Linode instances were left running.

## v4.18.0 directory-heavy reconciliation (official release)

Fresh controlled investigation reconciled the historical v4.16.0 Artic warm no-op
(**~4.1 / 3.5 s**) with the v4.17 campaign's **54.6 / 51.0 s** remeasurement:
the historical host reproduced seconds-level no-op; fresh g6-standard-4 Ubuntu
24.04 and g6-dedicated-4 Ubuntu 24.04 instances measured official v4.17.0 at
~2.6 s and ~2.2 s; the prior 27–28 s host had degraded metadata latency under
writeback/IO pressure after multi-GB full-build workloads. Artic has ~166k
unique content/output/metadata directories and ~1M metadata lookups per
no-op, so metadata latency is the dominant environmental variable. In-place
edits of hardlinked empty content placeholders affect all linked pages; atomic
replacement is used for single/ten-page benchmarks.

Official v4.18.0 (Linux SHA-256
`6e4b9421eda337f204544ba4cea11d361a80fed7645b82f4543cd6141855b9af`) reduces
registry-open sidecar validation cost with parallel allocation-light checks and
refreshes only mismatched directory snapshots:

| Metric (166,512 routes) | v4.17.0 official | v4.18.0 official/controlled candidate |
| --- | ---: | ---: |
| Warm no-op, g6-standard-4 Ubuntu 26.04 | 1.41 / 1.45 s | **0.94 / 0.95 s** (RSS ~149 MiB) |
| Warm no-op, g6-standard-4 Ubuntu 24.04 | 2.59–2.82 s | **1.73–2.00 s** |
| Warm no-op, g6-dedicated-4 Ubuntu 24.04 | 2.16–2.22 s | **1.56–1.70 s** |
| Atomic single / ten-page edit | — | **~1.89 / ~1.94 s** (Ubuntu 26.04) |
| Single/ten edit peak RSS | — | ~225 MiB (open gap vs 150 MiB target) |
| Faithful / agent full build, fresh host | 95.5 / 84.2 s | **87.7 / 87.0 s** ABBA; write-heavy range 124–170 s |

Directory topology (fresh Ubuntu 26.04 host, equivalent 166,512-page fixtures,
`NIFT_INFO_PACK_THRESHOLD=10`): warm no-op **0.337 s flat**, **0.376 s
Fitzwilliam-like**, **0.636 s directory-heavy**, **0.751 s Artic-like**; RSS
53/58/90/114 MiB. 500k/1M exploratory flat and Fitzwilliam-like runs scaled
roughly linearly; artic-like 500k/1M under write-heavy host pressure reached
51.8 s / 106.4 s no-op with 325/646 MiB RSS, illustrating the metadata
sensitivity. 2M/6.3M full builds were not run and are not claimed. Full
mechanism, host cohorts, raw evidence references and limitations:
`nift-dev/nift docs/performance/artic-reconciliation-v4.18.0.md`.

## v4.17.0 official release rebenchmark (2026-12-20)

Dedicated Linode g6-dedicated-4 (4 dedicated vCPU / 8 GiB, AMD EPYC 7713, host `114250335`). Official Linux binary SHA-256 `063cdc33b2b61cc5c34002f0c6d7ae1a1f7e1fd0da43b9c0892796bca3fd1319` (archive `0b32879d364e063db5f387a818258b45903cd39b0c240245740eee7bb15ecc5d`), release commit `876002025adbd8357ebd438334e7baefe6485a13`. Prepared corpus and templates were unchanged from the migration snapshot.

| Operation | `artic` v4.16.0 | `artic` v4.17.0 | `artic-agent` v4.16.0 | `artic-agent` v4.17.0 |
| --- | ---: | ---: | ---: | ---: |
| Full `build --all` | 195.2 s | 199.3 s (candidate run 178.8 s) | 149.6 s | 154.1 s (candidate run 136.3 s) |
| Warm no-op (3 runs, median) | 54.6 s | **27.95 s** (25.8–30.1) | 51.0 s | **27.07 s** (25.5–28.5) |
| Warm no-op peak RSS | 338 MiB | **152 MiB** | 338 MiB | **151 MiB** |

The host is metadata-latency sensitive because output/content paths use many unique directories; full-build differences are within run-to-run host variance (the candidate build on the same host was faster, 178.8/136.3 s), while no-op is about 2× faster and peak memory falls by more than half. Raw logs are in `evidence/v417/`. The migration still uses its own Python preparation/search stages; only the Nift full/no-op cells were rebenchmarked for this release.

## Pinned benchmark inputs

- Nift at original campaign: **v4.15.0**, SHA-256 `8feacba13c239d22b379d810fc037191c8e7b9ea6292dcd5282ca2dbe7e702fd` (historical evidence); current release: **v4.17.0**, SHA-256 `063cdc33b2b61cc5c34002f0c6d7ae1a1f7e1fd0da43b9c0892796bca3fd1319`.
- Dataset: pinned `api-data` snapshot (same commit/VERSION/hash as README).
- Source snapshots uploaded to the host: `artic-src.tar.gz` SHA-256 `38c19769e80b47491a33fa566a3134b91c4eb9bad15c1f463bdd9816e0bdfe71`; `artic-agent-src.tar.gz` SHA-256 `89a7a6ad5bcda6b7424a95dc5d24301190b7339a9c99a7cc53d57ffa37127ea4`; baseline Laravel payload `d9aca303d9f56afc7bb54afae465c9ff3eea776441cd0f49acff9821eac6f173`.
- **Snapshot qualification:** the host campaign ran before the final verification-hardening pass (titles/artist-description HTML rendering cleanup, footer/licence wording, extra raw-dataset checks and `nift build --all` default). Those changes affect generated text by under 0.8% (average HTML: 17,857.6 → 17,858.0 B faithful; 3,995.4 → 4,026.2 B agent) and do not touch Nift or the host. Build/render timings are not expected to move beyond run-to-run noise; final local output bytes are recorded in `investigation/ROUTE-INVENTORY.md`. Embedded agent run reports carry `pipeline: "faithful artic"` from the pre-fix `build.py` label; `bench-results.json` records this in `pipeline_label_note`.

## Build, scaling and incremental measurements (`evidence/benchmarks/bench-results.json`)

Full pipeline is `scripts/build.py --cold` (dataset validation, prepare, Nift build, redirects/rewrites, search index). Isolated stages run on the same prepared corpus. Values are **medians with ranges**; peak RSS is the GNU `time` maximum resident set size of the measured process. Faithful full-pipeline n=5 (recovered from the interrupted core run log); agent full-pipeline n=3; isolated prepare n=2; isolated `nift build --all` n=3; search index n=3.

| Measurement | Faithful `artic` | Agent `artic-agent` | Scope |
| --- | --- | --- | --- |
| Full pipeline | **279.0 s** (269.6–287.7) · 1,412.6 MiB | **235.9 s** (227.3–256.9) · 1,409.4 MiB | cold complete publication |
| Prepare + route registry | **151.4 s** (128.9–173.9) · 1,415.3 MiB | **132.5 s** (132.0–133.0) · 1,412.8 MiB | `scripts/prepare.py --force` |
| Nift `build --all` | **102.5 s** (100.9–112.5) · 354.7 MiB | **76.8 s** (74.7–86.0) · 354.8 MiB | 166,512 prepared pages |
| Search index | **5.0 s** (4.8–7.1) · 1,066.9 MiB | **4.2 s** (3.5–4.8) · 474.9 MiB | 166,251 records; 129.7 MB vs 54.5 MB |

The agent pipeline is ~43 s (15%) faster end-to-end and its Nift render is ~25.7 s faster; both spend roughly the same time in Python preprocessing and memory there (~1.4 GiB). Search indexing is modest in time but much lighter in memory for the row-array format.

**Page-generation scaling** (`nift build --all` over prepared subsets; non-artwork routes always retained):

| Tracked routes | Faithful time · RSS | Agent time · RSS |
| ---: | --- | --- |
| 27,385 (1k artworks) | 14.9 s · 69.6 MiB | 12.7 s · 69.2 MiB |
| 36,385 (10k) | 19.6 s · 85.1 MiB | 13.9 s · 83.6 MiB |
| 76,385 (50k) | 46.1 s · 160.2 MiB | 33.9 s · 161.3 MiB |
| 126,385 (100k) | 76.9 s · 257.5 MiB | 59.7 s · 255.4 MiB |
| 166,512 (full) | 110.8 s · 351.8 MiB | 86.9 s · 350.3 MiB |

Scaling is close to linear in tracked pages and peak render RSS is nearly identical across implementations (~352 MiB); the agent advantage is per-page render cost, not lower Nift working memory.

**Incremental runs** on a 36,385-route subset (10,000 artworks), n=2, medians:

| Case | Faithful | Agent | Note |
| --- | --- | --- | --- |
| No-op `nift build` | 36.8 s · 63.9 MiB | 39.2 s · 64.0 MiB | no output change |
| One artwork context edited | 36.3 s · 64.9 MiB | 37.4 s · 65.3 MiB | affected page re-rendered |
| Ten artwork contexts edited | 36.2 s · 65.3 MiB | 38.1 s · 65.2 MiB | affected pages re-rendered |
| Shared head template edited | 45.1 s (35.6–54.6) · 89.3 MiB | 43.8 s (36.0–51.5) · 85.6 MiB | two-run spread includes first-hit overhead |

A full `nift build --all` of the same 36,385-route subset took 21.8 s (faithful) and 15.5 s (agent): at this scale Nift v4.15.0's incremental metadata scan makes a no-op incremental build slower than a full render. At the full 166,512 pages, a no-op incremental probe was **timeout-bounded at 300 s and terminated for both implementations**; no full-size incremental latency is claimed. This is a Nift-core behaviour; Nift was not modified. Complete publications in this project use `nift build --all`.

## Runtime load tests (`evidence/benchmarks/runtime-results.json`)

Reproduced Laravel baseline: nginx 1.28.3 + PHP-FPM 8.5.4 + PostgreSQL 18 + deterministic local dataset adapter + API file cache (warm) or `API_CACHE_ENABLED=false` (uncached). Static migrations: nginx only, serving the committed HTML/assets via `try_files` (no PHP/DB/Node). `wrk -t2 -c20 -d10s` per page, `wrk -t4 -c100 -d10s` for the c100 row. Values are requests/sec and p99 latency on one 4-vCPU host.

| Page | Faithful static | Agent static | Laravel cached | Laravel uncached |
| --- | --- | --- | --- | --- |
| Artwork | 50,454/s · 2.9 ms | 53,834/s · 2.5 ms | 15.5/s · 1,700 ms | 2.7/s · 1,510 ms* |
| Artist | 51,752/s · 2.5 ms | 59,152/s · 2.7 ms | 29.1/s · 1,550 ms | 1.9/s · n/a* |
| Gallery | 54,711/s · 2.8 ms | 61,092/s · 2.6 ms | 37.9/s · 986 ms | 5.3/s · n/a* |
| Exhibition | 40,361/s · 16.7 ms | 58,646/s · 2.6 ms | 31.1/s · 938 ms | 24.8/s · 1,880 ms* |
| Home | 47,014/s · 2.7 ms | 49,339/s · 2.7 ms | — | — |
| Collection | 48,249/s · 2.5 ms | 52,944/s · 2.6 ms | — | — |
| Artwork @ c100 | 52,975/s · 7.6 ms | 46,113/s · 24.6 ms | 17.8/s · 2,000 ms | — |

`*` wrk socket timeouts occurred in five Laravel runs: cached artwork-c100 (148 timeouts / 178 wrk requests), uncached artwork (24/27), uncached artist (19/19), uncached gallery (53/53) and uncached exhibition (12/248). Completed-request throughput is therefore a lower bound; p99 is timeout-capped or unavailable where no distribution was printed. The intended contrast is architecture, not a precise production capacity claim: cached static nginx answers tens of thousands of requests/s from memory/disk, while each Laravel request boots PHP-FPM, queries PostgreSQL/cache and calls the adapter (or production API), taking hundreds of milliseconds to seconds. Production artic.edu uses CDN/caching layers outside this local reproduction.

Cold artwork GETs (three tries each): static faithful max 0.48 ms, static agent 0.28 ms, Laravel max 1,499 ms (first-hit warmup; subsequent 0.21–0.26 s). Peak sampled process-group RSS during the load campaign (0.25 s samples): nginx 32.2 MiB, PHP-FPM pool 390.7 MiB, adapter 529.4 MiB, PostgreSQL 248.1 MiB. These are separate persistent pools, not a summed process-tree metric.

Footprint on the host: nginx HTML/assets roots ~2.98 GB faithful and ~665 MB agent (without search indexes/redirects); compiled assets 2.11 MB faithful vs 23.6 KB agent; Laravel checkout 405 MB total (vendor 386 MB), database 26.5 MB, plus runtime processes. Nift binary is 11.1 MB.

## Maintenance trial (`evidence/maintenance/results.json`, `investigation/AGENT-MAINTENANCE.md`)

Five equivalent tasks were attempted once each (M1 artwork begin/end dates; M2 shared footer note; M3 dataset artwork date update; M4 repair injected broken footer link; M5 add a 986-route classification family). All succeeded with zero regressions detected in both Nift migrations; Laravel was exercised on its live reproduction. Representative measured command costs: M1 faithful prepare 32.7 s + build 20.1 s vs agent 32.0 s + 13.4 s (Laravel presenter + curl 0.57 s); M2 19.9 s vs 13.6 s; M3 faithful prepare 27.6 s + index 3.4 s + build 20.9 s vs agent 28.0 s + 2.0 s + 13.4 s (Laravel live 0.57 s); M4 fix build 21.1 s vs 14.0 s; M5 prepare 28.0 s + build 20.8 s vs agent 28.8 s + 15.4 s (Laravel route/controller/view curl 200 in 0.32 s). Token consumption is not exposed by the harness and is recorded as unavailable; one attempt per task by the same agent is not a productivity study. M5 exists only in disposable worktrees; both published repositories keep the frozen 166,512-route dataset scope.

## Honest limits

- One 4-vCPU host in one region; absolute timings are hardware- and cache-specific. No workstation/CI cohort is mixed into these medians.
- The Laravel baseline is the reproducible local public-data subset, not production artic.edu; the local adapter is a stand-in for the production API, and nginx used `try_files` in the load test while the full 166,001-rule redirect/rewrite map is exercised by `scripts/serve.py` and `scripts/verify.py`.
- Full-size incremental metadata scanning did not complete within 300 s and was terminated; results for the 36,385-route subset are reported separately.
- No token/economic productivity metric was captured; maintenance observations are directional and qualitative alongside measured command times.
