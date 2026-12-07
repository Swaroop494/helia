# Engineering decisions

- Scope: Record external administration, long/paid campaigns and optional research extensions as blocked/unverified rather than inventing credentials, results or unsupported integrations.
- Failure completion: Infrastructure/cache errors leave an arm resumable after other rounds and arms finish; failed generation is never silently marked complete.

- C13: Reports generate portable HTML and SVG without plotting dependencies, with seed-mean feedback learning curves and the same arm-summary metrics in Markdown and HTML.

- C12: Bugcheck evaluates saved arm/seed suites against a reverse-patched disposable snapshot, refuses synthetic/changed targets, and requires stable failure evidence (verification record v2).

- C11: Versioned arm summaries bootstrap held-out scores across seeds with a fixed RNG; fewer than two seeds and zero-denominator rates remain undefined.

- C10: Estimate is offline config arithmetic with a hard API cap and explicitly assumption-based timeout-scaled time, excluding unknown startup/triage costs.

- B9: Doctor probes engine availability with a ten-second limit and reports dependency/key presence and free disk; structured run events omit prompts, keys and exception bodies.

- B8: Config v3 rejects nonfinite costs/timeouts, empty paths and out-of-range seeds/work limits; bound Git/image inspection and fix container hash seeding while retaining container CPU/memory/PID limits.

- B7: Retry transient provider/container failures at most three times with exponential backoff and fresh spend reservations; isolate round/arm errors and preserve partial runs.

- A6: Lock v2 stores host and PID; only verified-dead local owners are reclaimed under an exclusive acquisition guard, while legacy/foreign/ambiguous locks remain blocked.

- A5: Audit combines licence evidence and source size with an initial isolated suite plus three reruns; licence approval remains explicit human review.

- A4: Matrix runs have one folder and dollar cap per repository/arm/seed tuple; manifest v2 explicitly records config hash alongside target and Helia commit provenance.

- A3: Export rerun-verified bug leads as standalone pytest repro modules; minimization removes unrelated tests without claiming globally minimal inputs.

- A2: Config v2 adds a persistent run-wide dollar cap; replay is the default, dry-run only validates configuration, and paid calls require both --live and the key.

- A1: Retain metered CoverUp import; automatic paid launch is blocked until a version-pinned spend-enforcing gateway exists (upstream CLI has concurrency/rate limits but no monetary cap).

- Random ablation (2026-12-05): `random` receives the same feedback as `guided` with random choices; `one-shot` gets random choices without feedback. With one seed, `one-shot` and `random` draw the same region/category sequence, a deliberate paired comparison.

- Sampling (2026-12-05): The cache key includes `seed:round` but not the arm, so identical prompts stay paired across arms and resume replays exactly. No sampling parameters are sent to the provider.

- Policy (2026-12-05): Category statistics are shared across regions because per-region statistics cannot accumulate in 10 rounds; region priority counts only lines the region owns. The H4 claim covers this shared bandit plus region priority.

- Prompt budget (2026-12-05): Observations precede the target source; later sections are individually capped and the repository map is trimmed first.

- Images (2026-12-05): All targets share `helia-runner:local`; the unbuilt `helia-cachetools:locked` reference is gone. tabulate's optional numpy/pandas/wcwidth were not installed, so 37 of its tests skipped; they are now added (see Target extras below).

- Evidence files (2026-12-05): `targets/runtime-audit.json` (~17 MB) and history evidence are CI artifacts and gitignored; the docs record their summary figures.

- Observations (2026-12-05): Each observation names its region and the target region's failures fill the window first. Filtering to the target region only was rejected: with 72-181 regions and 10 rounds, most prompts would get no feedback.

- Generator model (2026-12-05): `claude-opus-5-5` with `max_tokens: 16000`, because its thinking cannot be disabled and shares `max_tokens`. Server-side refusal fallbacks are not enabled: a fallback model's tests would enter an arm under another model's name and break the CoverUp model match. A refusal rejects the round instead.

- CoverUp (2026-12-05): Bundles are packaged from a manual, operator-capped run (see `docs/phase3-generators.md`); decision A1 (no automatic launcher) stands.

- Target extras (2026-12-05): The runner image installs tabulate's optional numpy (<2, for the pinned tests' dtype aliases), pandas and wcwidth through the `targets` extra in `requirements.lock`. tabulate now skips 1 test instead of 37, so mutants on those paths are reachable by every arm. All three targets re-qualified locally (3 runs each; tabulate ~18 s).

- Hardening (2026-12-07): MIT licence. Line-length lint stays off to avoid reformatting the repository. The implementation hash covers `src/helia`, `contracts` and the lock file (installed versions without one). Campaign configs set `replay_only: false`; the key, `--live`, a clean tag and the caps still gate spend.
