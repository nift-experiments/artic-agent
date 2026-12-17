<!-- nift:migration:start -->
## Nift migration

This project is being migrated to Nift.

Read MIGRATION.md for the method, investigation/STATUS.md for where the
migration is, and HANDOVER.md for current state.
The initial Nift scaffold is placeholder; the baseline must be frozen before
any content translation.
Preserve the source baseline until parity verification is complete.
Follow migration checkpoints. Framework islands are valid Nift architecture;
Nift generation composes with independently prepared browser-side bundles.
Prove parity, then profile/optimize, revalidate full parity, and benchmark.
Maintain route/content/behaviour parity unless divergence is explicitly approved.
Record and classify known divergences (investigation/KNOWN-DIVERGENCES.md).
Do not modify Nift core to solve source-project compatibility gaps without
stopping and reporting the requirement.
Prefer compatibility adapters/stages over rewriting source semantics solely for
cleanliness.
Run the required parity/build checks before checkpoint commits.
Update HANDOVER.md and investigation/STATUS.md after meaningful checkpoints.
Do not declare completion without clean-checkout verification.
<!-- nift:migration:end -->


<!-- project-specific:migration -->
## Project-specific instructions — Art Institute of Chicago experiment

- This is an unofficial Nift Labs migration experiment; never imply affiliation with or endorsement by the Art Institute of Chicago.
- Keep upstream source and dataset pins exact; do not fetch live `api.artic.edu` or scrape production pages. Use `scripts/fetch_data.py` and the pinned archive.
- Run `python3 scripts/fetch_data.py`, then `python3 scripts/build.py --cold`, then `python3 scripts/verify.py` before checkpoint commits. For cross-implementation parity run `python3 scripts/verify.py --compare ../artic` from `artic-agent` (or `--compare ../artic-agent` from `artic`).
- Preserve the generated Nift `MIGRATION.md` / `HANDOVER.md` workflow and managed block in this file. Keep `investigation/STATUS.md`, `HANDOVER.md` and evidence current.
- Data preprocessing (`scripts/prepare.py`) and template rendering are separate measured stages. Do not move HTML page generation out of Nift into Python; do not hardcode generated pages.
- No restricted imagery or image redistribution. Image slots remain placeholder elements; no remote image requests.
- Never commit `.data/`, `generated/`, `content/` placeholders, generated HTML or search indexes; commit scripts, templates, static assets, `.nift/tracked.json`, evidence summaries and documentation.
- Nift is v4.15.0 unchanged. If Nift core is found to be a bottleneck, document a reproducible example in `investigation/`; do not modify or release Nift during this campaign.
- Licence: AGPL-3.0-or-later; preserve upstream notices and per-record dataset attribution.
<!-- /project-specific:migration -->
