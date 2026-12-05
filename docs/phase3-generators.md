# Phase 3: generators (2026-12-05)

Covers audit steps 9 and 10 ([audit](audit-2026-12-05.md) section 4) and the two items audit
section 10 asked to settle before the live pilot. Phase 2 (Docker, image, target checks) runs in
a separate session and is not covered here.

## Changes

| Item | Change |
|---|---|
| Observations tied to regions | Each prompt observation now carries its `region`. Failures from the target region fill the 10-item window first, then the most recent others. The failure summary no longer says "this region". Signatures are unchanged (they hash the exception type and message, not the summary). |
| Truncated or refused replies | `LLMResponse` records `stop_reason`. A round whose reply stopped at `max_tokens` or `refusal` is rejected with that reason instead of a bare parse error. The client timeout rose from 60 s to 600 s (the SDK default) because thinking shares `max_tokens`. |
| Model and prices | `claude-opus-5-5` at $4 / $20 per 1M tokens (first-party API rates in the Claude API reference bundled with Claude Code, cached 2026-11-03). Set in the three experiment configs and the pilot config, with `max_tokens: 16000`. |
| Pilot config | `configs/pilot-toolz.yaml`: toolz, seed 0, arms repo/one-shot/guided/random, 10 rounds, live. |
| CoverUp bundles | `helia.baselines.build_coverup_bundle` and `scripts/package_coverup.py` write a `seed-N.json` bundle that `load_coverup` accepts. Manual procedure below. No launcher was added (decision A1 stands). |

## Budget arithmetic

One call reserves about (prompt bytes + 1024) x $4/1M + 16,000 x $20/1M. With the 24,000-character
prompt cap that is about $0.42. Ten calls therefore fit `budget_usd: 5` per arm.

- Pilot (`helia run`): three generating arms share one run, so `run_budget_usd: 15`. A smaller cap
  would stop `random`, which runs after `guided`, and bias H4. `helia estimate` reports a $15 cap
  and 30 calls.
- Campaign (`helia experiment`): each repository/arm/seed tuple has its own run folder and its own
  $5 cap. Worst case is 30 generating tuples x about $4.20 = about $126 per target. Actual spend
  will be lower; the pilot measures it.

Each generating arm makes at most 10 calls. A timed-out request counts as transient and is retried
up to twice with a fresh reservation, so a slow model can use up calls faster than rounds.

## Live pilot: not run

Docker now works (Phase 2). Still blocked on `ANTHROPIC_API_KEY`, which is not set, and on the
owner's approval for paid calls. When all three are in place:

```
helia doctor
helia estimate configs/pilot-toolz.yaml
helia run configs/pilot-toolz.yaml --live
helia report runs/<run-id>
```

Check afterwards: the measured cost per call, how many rounds were rejected with `stop_reason`
`max_tokens`, and the valid-test rate per arm. If truncation is common, raise `max_tokens` (the
config allows up to 32,768) and re-check the budget arithmetic.

## CoverUp bundles (manual procedure)

The upstream CoverUp CLI has no monetary cap (decision A1), so the operator enforces it.

1. Use a separate API key for CoverUp only, so its spend can be read separately in the Console. If
   the organization offers a spend limit on a workspace, put the key in a workspace limited to the
   arm budget (`budget_usd`, $5). Otherwise the limit is not enforced by the provider; stop the run
   by hand. This was not checked against the account. The run must also stop at `max_calls`
   API requests (10): `load_coverup` refuses a bundle with more calls or higher cost. Watch the
   request count and stop by hand; no CoverUp flag for this was checked.
2. Copy the pinned target checkout to a scratch folder. CoverUp writes tests into the repository,
   and the bundle's `target_hash` must come from the untouched checkout.
3. Run the pinned CoverUp version in the copy with the same model as the experiment config
   (`claude-opus-5-5`). Follow that version's own CLI documentation.
4. Record the billed cost and the number of API requests from the Console.
5. Package one bundle per seed:

   ```
   python scripts/package_coverup.py targets/checkouts/toolz <copy>/tests targets/coverup/toolz \
       --seed 0 --model claude-opus-5-5 --coverup-version <version> --cost-usd <cost> --calls <n>
   ```

`load_coverup` rejects a bundle whose target hash, seed or model differs from the experiment, or
whose cost or call count exceeds the arm budget. No bundles have been produced.

## Verification

After merging Phase 2: with `HELIA_DOCKER_IMAGE=helia-runner:local`, pytest 76 passed
(Docker integration included); `helia run configs/pilot-toolz.yaml --dry-run` validates
against the real toolz checkout.

Before the merge:

Windows, Python 3.12, fakes only: pytest 75 passed, 1 skipped (Docker integration); ruff and mypy
pass; `helia run configs/demo.yaml` completes; `helia estimate` validates the pilot and the three
experiment configs. No live API call, Docker run or CoverUp run was made.

Runs created before this change cannot resume (the implementation hash changed).
