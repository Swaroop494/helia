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
- A5 done: combined licence/size/timing audit with baseline plus three reruns; real
  target runtime qualification remains blocked on the local Linux Docker engine.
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

- Local Windows/WSL engine execution, real image build, target-specific dependency-lock
  review, broader historical bug curation, paid generation and full 3-repo/10-seed
  campaign remain unverified; they require external runtime/data or prohibited jobs.
- Whole-program call analysis, overlapping-module dedupe, warm containers, in-job
  xdist, cross-repository aggregate inference, optional Pynguin/mini-swe-agent/
  TestGenEval/Q-learning/dashboard extensions remain unimplemented. They require
  independent designs and dependency/runtime validation; no results are simulated.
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
  are deliberately limited; multi-repository aggregate inference is not implemented.
- Optional Could-tier Pynguin, mini-swe-agent, TestGenEval, Q-learning and web dashboard
  are not implemented. They are extensions, not silently simulated baseline results.
- The GitHub repository and CI exist. Branch protection, real CODEOWNERS handles, a Projects
  board, milestones, hosted LLM secrets and release tags remain pending.
- No paid runs or full research campaign have been executed. Results from fake mode
  must never be used as H1-H5 evidence.

## Next verification gate

- A1 blocked: upstream CoverUp CLI has no monetary spend-cap hook; launching with a
  timeout or token-rate limit would not enforce the requested cap. Keep the validated
  bundle importer until a metered gateway is available. Inspected upstream source:
  https://github.com/plasma-umass/coverup/blob/main/src/coverup/coverup.py.

Docker checks pass locally. Next: tie observations to the target region (audit section 10)
and decide the tabulate optional dependencies. Then supply the Anthropic model, price, cap and
key; run a one-seed live pilot on toolz; prepare metered
CoverUp bundles; freeze and tag source/configuration; then run the three target
configurations with ten seeds each and write the measured hypothesis report.

