# Implementation and verification ledger

## Phase 4 experiments (2026-12-06)

See [the campaign runbook](campaign.md). Done: `helia aggregate` (cross-repository pooling,
Holm correction, H2 failure-discovery AUC, H4 late-reward and category-share trajectories) and
the [threats to validity](threats-to-validity.md). Not done: the live pilot, CoverUp bundles,
freeze tag, 3x5x10 campaign and results; they need the API key and approval.

## Phase 3 generators (2026-12-05)

See [the Phase 3 record](phase3-generators.md). Done: observations name their region, truncated
or refused replies are rejected with their stop reason, model and prices are set, a toolz pilot
config and a CoverUp bundle packager exist. The paid pilot and CoverUp bundles were not run.

## Local execution (2026-12-05)

See [audit section 12](audit-2026-12-05.md#12-phase-2-execution-2026-12-05). On Windows with
Docker Desktop: image built, Docker integration test passed, all three targets qualified
(3 runs each, under 11 s), Toolz historical bug confirmed, 74 tests passed with none skipped.
`configs/experiment.yaml` now uses `helia-runner:local`. tabulate skips 37 tests that need
numpy, pandas or wcwidth; these were added later (see decisions, "Target extras"), leaving 1 skip.

## Validity fixes (2026-12-05)

See [the audit and completion plan](audit-2026-12-05.md). Fixed: the `random` arm duplicated
`one-shot`; prompt truncation could drop feedback; repeated prompts reused one cached sample;
the category bandit was per region and classes recounted method lines; live requests sent a
sampling parameter current models reject. Verified locally with fakes only.

## Robustness follow-up (2026-11-11)

- CLI handles malformed YAML and Ctrl+C cleanly, and returns a failure status when
  a matrix contains errors after processing its remaining tuples.
- Indexing prunes ignored directories, honors Python encoding cookies, records invalid
  source diagnostics, and rejects inputs above 10,000 Python files, 2 MB per file or
  50 MB total. These limits are not a hard controller memory/CPU sandbox. Repository
  hashing streams individual files instead of loading their entire contents.
- Repository paths normalize Windows separators and reject duplicates and NUL bytes.
- Generated-test counts exclude nested functions and uncollectible ordinary classes;
  assertions must occur inside candidate tests. Prompt limits include target source.
- Overlapping top-level tests are rejected when normalized bodies and supporting
  imports/helpers/fixtures match an accepted module. Class-method overlap and
  equivalent tests with different support contexts remain undetected.
- External runtime/admin work, automatic metered CoverUp generation, input reduction,
  whole-program analysis and optional research extensions remain outstanding.

## Engineering pass (2026-11-11)

- A1 blocked: automatic CoverUp launch needs a version-pinned monetary-cap gateway;
  existing metered import is preserved. No uncapped launcher was added.
- A2 done: explicit live/key gate, replay default, config-only dry run, persistent
  run-wide API cap and per-arm logical budgets; fake provider tests only.
- A3 done: existing repeated triage/minimization now exports standalone bug-lead repros.
  Input-level delta debugging remains outside module minimization.
- A4 done: repository x arm x seed runner, per-tuple folders, resume/idempotence tests,
  config hash and Git provenance in manifest v2.
- A5 done: combined licence/size/timing audit with baseline plus three reruns. Runtime
  qualification was later run on Docker Desktop (Windows) and in Linux CI; see Phase 2 above.
- A6 done: verified-dead local owner reclamation, serialized claimants, conservative
  handling of malformed/legacy/foreign locks and interrupted acquisition guards.
- B7 done: bounded backoff for transient LLM/Docker failures, conservative retry
  reservations, round/arm error isolation and resumable partial results.
- B8 implemented with limits: config v3 validates finite values, path lists, seeds and
  work limits; provider, Git, Docker calls have timeouts and containers retain resource
  limits. Arbitrary target nondeterminism and controller memory for very large source
  trees are not hard-bounded; stronger host-level isolation remains unverified.
- B9 done: JSONL lifecycle events; doctor probes engine, dependencies, key presence
  and available disk without printing credentials.
- C10 done: offline cost cap and timeout-based time estimate with stated exclusions.
- C11 done: seed bootstrap held-out score intervals, valid-test rate and cost/kill
  summary; undefined denominators and insufficient seeds are explicit.
- C12 done: bugcheck checks each saved arm/seed against an isolated reverse patch;
  rejects synthetic or mismatched targets and requires stable differential failures.
- C13 done: Markdown/HTML comparison tables and dependency-free SVG learning curves.
- Verification: ruff and mypy pass; 55 local tests pass, 1 Docker integration test is
  skipped. No paid calls, real target campaigns, dependency installs or long jobs run.

### Remaining documented scope and blocked verification

- Superseded by Phase 2 (2026-12-05): local Docker Desktop execution, the real image build
  and target qualification are done. Still open: broader historical bug curation, paid
  generation and the full 3-repo/10-seed campaign, which need the API key, spend approval
  and wall-clock time.
- Whole-program call analysis, broader overlap dedupe (class methods and differing support
  context), warm containers, in-job xdist, optional Pynguin/mini-swe-agent/TestGenEval/
  Q-learning/dashboard extensions remain unimplemented. They require independent designs
  and dependency/runtime validation; no results are simulated. Cross-repository aggregation
  was added in Phase 4 (see above).
- Branch protection, real CODEOWNERS identities, Projects/milestones, hosted secrets
  and release tags remain blocked on external repository administration and identity
  information. No credentials, identities or release approvals are fabricated.
- Automatic H2/H4 causal verdicts remain intentionally limited; curves and policy
  evidence are exported for interpretation, not asserted as research conclusions.

## Implemented

- M1: AST files/functions/classes, qualified names, conservative static call relationships,
  fixtures/test examples, parse diagnostics, dynamic per-test coverage and test selection.
- M2: Cosmic Ray sessions, stable mutant identities, caps, seeded file/function sampling,
  fixed feedback/held-out partition and stored metadata.
- M3: bounded parallel Docker slots with fresh containers, pinned dependency export,
  network isolation, non-root user, resource limits, timeouts, structured pytest outcomes.
- M4: conservative kills, failure taxonomy, normalized signatures, feedback-only analysis.
- M5: original-source context, Anthropic client, cache, budget reservations, syntax validation,
  structural module dedupe, repeated suite validation, quarantine and valid-test counts.
- M6: priority/exploration region choice, a shared UCB category bandit, configurable rewards, logs.
- M7: repo, independent one-shot, guided and random arms; provenance-checked CoverUp import.
- M8: strict YAML configs, run stores, resume, seeds, sweeps, metrics CSV, optional plots,
  paired estimates and conservative H1-H5 report sections.
- M9: flaky/invalid/infrastructure/bug-lead triage and historical-fix differential verification.

## Limitations and unfinished scope

- The Docker image build, sandbox integration test, pinned target qualification and
  historical check pass both in Linux CI and locally on Windows with Docker Desktop
  (2026-12-05).
- Three target commits are pinned and checked out. Static audit verifies permissive licence
  texts and 1k-10k source lines (see `targets/static-audit.json`). CI runs their original
  suites three times in Docker, requires each to pass within one minute and uploads its
  runtime audit artifact. Target-specific dependency locks for broader configurations
  still need review beyond these passing baseline suites.
- CoverUp generation is external. The adapter validates supplied provenance and cost but
  cannot attest to or limit that external producer's API requests. Full automatic CoverUp
  orchestration needs a metered API gateway or a version-specific budget hook.
- Triage offers an optional budgeted semantic LLM judge (`triage_judge: true`) and removes
  unrelated top-level tests while checking reproduction. The default conservatively records
  leads for review. Input-level delta debugging is not implemented. A Toolz fix for
  `merge_with` is curated and its reverse-patch differential check passes in Linux CI;
  additional historical fixes would widen real-bug evaluation.
- AST call relationships are approximate, not a whole-program points-to analysis.
  Overlap dedupe covers top-level tests with identical supporting context only.
- Fresh Docker containers trade startup speed for isolation; warm-container reuse and
  pytest-xdist inside individual jobs are not implemented. Parallelism is across mutants.
- H2/H4 need interpretation of per-round trajectories and policy logs. Automatic verdicts
  are deliberately limited. `helia aggregate` pools repositories with Holm correction and
  refuses synthetic or mixed inputs; its verdicts still need interpretation before use.
- Optional Could-tier Pynguin, mini-swe-agent, TestGenEval, Q-learning and web dashboard
  are not implemented. They are extensions, not silently simulated baseline results.
- The GitHub repository and CI exist. Branch protection, real CODEOWNERS handles, a Projects
  board, milestones, hosted LLM secrets and release tags remain pending.
- No paid runs or full research campaign have been executed. Results from fake mode
  must never be used as H1-H5 evidence.

## Remaining work and phase mapping (2026-12-06)

Checked against the repository on 2026-12-06. Items marked done are not open work.

| Item | Audit step | Status | Gate |
| --- | --- | --- | --- |
| Observations tied to target region (audit section 10) | follow-up | Done | [Phase 3](phase3-generators.md) |
| tabulate optional dependencies | 7 | Done (decision in [decisions](decisions.md)) | Phase 2 |
| Docker image build, Docker integration test, target qualification | 6, 8 | Done on Windows Docker Desktop (2026-12-05); CI last confirmed on Phase 1 HEAD, not re-checked on current HEAD | Phase 2 |
| Campaign configs set `replay_only: true`, so `--live` makes no paid calls | 12 | Open, pre-freeze | Decision: set `false` in the three experiment configs, commit, then tag. Spend-enabling, so owner approval is needed. `estimate` shows a $0 cap until then. |
| Live pilot, toolz, one seed | 9 | Open | Needs `ANTHROPIC_API_KEY` and spend approval (about $15 cap, 30 calls) |
| CoverUp bundles | 10 | Open | Manual, operator-capped run; no spend-cap hook upstream (A1) |
| Freeze tag (`v1.0-freeze`) | 11 | Open | After the pilot; any later commit, including docs, needs a new tag |
| Campaign 3 targets x 5 arms x 10 seeds | 12 | Open | About $126 worst case per target (about $378 total) |
| Bug-lead confirmation and more historical fixes | 14 | Open | Manual research on target histories |
| LICENSE | 15 | Open | No LICENSE file exists in the repository |
| CODEOWNERS handles, branch protection | 15 | Open | Placeholder handles in `.github/CODEOWNERS`; repository administration |
| Projects board, milestones, hosted LLM secret, release tags | not in audit table | Open | External administration and identity |
| Remove `graphify-out/cache/` from git | 16 | Open | 1.2 MB of cache files are tracked |
| Split `_run_arm`, type hints, wider ruff rules, coverage in CI | 17 | Open | CI runs no coverage gate; ruff selects E4, E7, E9, F, I |
| `implementation_hash` assumes a source checkout with `uv.lock` | 18 | Open | `controller/__init__.py` reads `uv.lock` from the tool root |

Phase 5 (hardening) in the audit is steps 15–18. Phase 5 is therefore only part of the
remaining work: the rest is blocked pilot and campaign work (Phases 3–4) and external
administration. Steps 17 and 18 change `src/` and therefore `implementation_hash`, which
refuses resume of earlier runs and requires a new freeze tag. Decide whether they land before the pilot and freeze
(recommended, so the frozen code is the reviewed code) or after the campaign.

## Next verification gate

- A1 blocked: upstream CoverUp CLI has no monetary spend-cap hook; launching with a
  timeout or token-rate limit would not enforce the requested cap. Keep the validated
  bundle importer until a metered gateway is available. Inspected upstream source:
  https://github.com/plasma-umass/coverup/blob/main/src/coverup/coverup.py.

Order: supply the Anthropic key and approve spend; run the one-seed live pilot on toolz;
produce CoverUp bundles; decide the campaign `replay_only` value and the Phase 5 items above;
commit, then freeze and tag; run the three
target configurations with ten seeds each; aggregate and write the measured report. See the
[execution guide](execution-guide.md) for the commands.

