# Phase 4: campaign runbook and handoff (2026-12-06)

Everything the campaign needs is built and tested with fakes. What remains needs the API key,
owner approval for spend, and wall-clock time. Nothing here has been run live.

## What Phase 4 added

| Audit step | Result |
|---|---|
| 13 aggregation | `helia aggregate <out> <run-dir|runs-dir>...` pools finished tuples across repositories into `aggregate.json` and `aggregate.md`. Paired seed bootstrap, two-sided p, Holm correction per family. |
| 13 H2 | Failure-discovery AUC: unique signatures summed over generation rounds, guided vs one-shot. Per-round means are in the trajectories section. |
| 13 H4 | Two measures, guided vs random: held-out score, and mean policy reward in the second half of the rounds. The top-category share is reported per arm as descriptive evidence only. |
| 14 threats | [Threats to validity](threats-to-validity.md). |
| 11, 12, 14 | Procedure below; not executed. |

Refusals: synthetic and measured runs are never pooled, and a repository/arm/seed seen twice is
an error. Synthetic input yields "no research conclusion" for every verdict. Pooled results need
two or more repositories; one repository still gets its own corrected table.

## Procedure (needs the key and spend approval)

1. Set `ANTHROPIC_API_KEY`. `helia doctor` must show the key present and Docker reachable.
2. Pilot: `helia estimate configs/pilot-toolz.yaml`, then `helia run configs/pilot-toolz.yaml --live`
   ([details](phase3-generators.md)). Check cost per call, `max_tokens` rejections and valid-test
   rate. Adjust `max_tokens` and budgets in all configs if needed, before freezing.
3. CoverUp bundles: manual capped procedure in the Phase 3 record, one bundle per seed per target
   under `targets/coverup/<target>`. Without them the `coverup` arm fails per tuple (the other
   arms are unaffected) and H5 is reported as insufficient evidence.
4. Freeze: the tree must be clean, the targets clean, and HEAD exactly tagged, or live runs are
   refused (`require_tag`). Run `git tag v1.0-freeze` on the final commit. Any later commit,
   including documentation, must be tagged before live runs or resumes can start, because the tag
   must be on HEAD.
5. Campaign: `helia experiment configs/experiment.yaml configs/experiment-toolz.yaml configs/experiment-tabulate.yaml --live`.
   Worst case is about $126 per target; interrupt and rerun the same command to resume.
6. `helia report <run-dir>` per tuple is automatic. Then `helia aggregate runs/campaign-summary runs/campaign`.
   Campaign tuples live under `runs/campaign` so the demo and pilot runs are never pooled; after
   a config change, delete stale tuple folders (the duplicate-result error names them).
7. Confirm bug leads by hand and curate more historical fixes (`helia bugcheck`); fill in the
   results and update the threats document with the measured numbers.

## Not done

- The paid campaign and results (step 12), further historical bugs (needs manual research on the
  targets' histories; one Toolz fix is curated), tagging (it must follow the pilot), LICENSE,
  CODEOWNERS and branch protection (owner identity), hardening items 16-18.
