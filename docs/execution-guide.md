# Execution guide: setup, Docker, demo walkthrough and full experiment cycle

This guide shows how to run every part of Helia, from a fresh clone to a completed measured
campaign. It is written as a sequence of stages. Each stage states what it needs, the exact
commands, what you should see, and how to recover if it fails.

Commands were checked on **2026-12-06** on Windows 11 with Docker Desktop 29.10.1 (WSL 2
backend) and uv 0.13.7. Where a result is shown, it is the output observed in that check.
Shell examples are given for Windows PowerShell and for bash (Git Bash, Linux, macOS).

> **Paid and gated stages.** Stages 8, 9 and 11 call the Anthropic API and spend money. Stage 7
> prepares `ANTHROPIC_API_KEY`, and Stage 10 is a git tag. Paid stages need the key, an explicit
> `--live` flag and approval of the spend. Nothing in this guide has been run live. Stages 0 to 6
> cost nothing and make no model calls.

Field-by-field definitions of every configuration key are in the
[README configuration reference](../README.md#configuration-reference). Remaining work and
its phase mapping are in [the implementation ledger](implementation-status.md#remaining-work-and-phase-mapping-2026-12-06).

---

## Stage 0. Prerequisites

| Requirement | Used for | Check |
| --- | --- | --- |
| Python 3.12 (3.11 to 3.14 are accepted by `pyproject.toml`; 3.12 is the reference, and the runner image uses 3.12.10) | Controller | `uv python list` |
| [uv](https://docs.astral.sh/uv/) (CI pins 0.7.13) | Environment and commands | `uv --version` |
| Git on `PATH` | Target clones, Git provenance in manifests | `git --version` |
| Docker Desktop with the WSL 2 backend (Windows), or Docker Engine (Linux) | Every target test job | `docker info` shows a server version |
| About 1 GB free disk (checked by `helia doctor`; real runs need far more for target data and caches) | Runs and cache | `helia doctor` |
| Network access to GitHub and Docker Hub or the base image registry | Target clones and the first image build | — |
| `ANTHROPIC_API_KEY` | Stages 8 to 11 only | `helia doctor` reports `api_key_set` |

Start Docker Desktop and wait until its engine is running before Stage 4.

---

## Stage 1. Install and verify the checkout

From the repository root:

```sh
uv sync --frozen --extra dev
```

`--frozen` installs exactly what `uv.lock` records. Optional extras:

| Extra | Installs | When |
| --- | --- | --- |
| `dev` | ruff, mypy, pytest-cov, type stubs | Always, for development |
| `plots` | matplotlib | To use `helia plot` (PNG learning curves) |
| `coverup` | the CoverUp package | Only for the manual bundle step (Stage 9). Helia never imports it. |
| `targets` | numpy <2, pandas, wcwidth | Only in the runner image, for the tabulate target |

Run the local checks:

```sh
uv run ruff check .
uv run mypy src contracts
uv run pytest -q
uv run helia doctor
```

Expected results from the 2026-12-06 check:

- ruff: `All checks passed!`
- mypy: `Success: no issues found in 30 source files`
- pytest: `76 passed, 1 skipped`. The skip is the Docker integration test, which needs an image
  (Stage 4).
- `helia doctor` prints JSON. `"ready": true` means the Docker engine answered, all Python
  dependencies import, and disk space is sufficient. `"api_key_set": false` is expected until
  Stage 8.

---

## Stage 2. Build and test the Docker runner

Every target test job runs in this image. Helia has no host-execution fallback.

### 2.1 Build the image

```sh
docker build -f docker/Dockerfile -t helia-runner:local .
```

The Dockerfile starts from `python:3.12.10-slim`, installs `requirements.lock` with
`pip install --require-hashes` (so every package is hash-pinned, including the tabulate extras),
copies the two worker files (`worker.py`, `helia_plugin.py`), and sets the default user to
`65534:65534` in `/work`. Target dependencies are installed at build time. No package is installed
while tests run.

The first build downloads the base image and every pinned wheel. Later builds are cached.
The configs refer to this tag as `helia-runner:local`. CI builds `helia-runner:ci` from the same file.

### 2.2 Run the Docker integration test

PowerShell:

```powershell
$env:HELIA_DOCKER_IMAGE = "helia-runner:local"
uv run pytest -q tests/test_docker_integration.py
```

bash:

```sh
HELIA_DOCKER_IMAGE=helia-runner:local uv run pytest -q tests/test_docker_integration.py
```

Expected: `1 passed`. The test checks the sandbox settings below by running real containers.

### 2.3 What every job container enforces

Taken from `src/helia/executor/__init__.py`:

| Setting | Effect |
| --- | --- |
| `--network=none` | No network access during tests |
| `--read-only` plus two `tmpfs` mounts | Root filesystem is read-only. `/tmp` is 128 MB and `/work` is 512 MB |
| `--user=65534:65534` | Non-root identity |
| `--cap-drop=ALL`, `--security-opt=no-new-privileges` | No Linux capabilities, no privilege escalation |
| `--pids-limit=128`, `--memory` (default `1g`), `--cpus=1` | Process, memory and CPU limits |
| `--rm`, one container per job | Nothing persists between jobs |
| Only a repository snapshot and a disposable output directory are mounted | Targets and the cache are not writable from tests |

These protect against ordinary test code. They do not stop kernel exploits or hostile hardware;
stronger host isolation is listed as unverified in the [implementation ledger](implementation-status.md).

---

## Stage 3. Demo walkthrough: a full synthetic cycle (free, no network)

The demo uses `FakeExecutor` and `FakeLLM`. It runs no target code and makes no API calls. Its
output is marked `SYNTHETIC DEMO - NOT RESEARCH EVIDENCE` and cannot support any hypothesis. Use
it to learn the artifacts and to smoke-test the pipeline.

### 3.1 Inspect the configuration

```sh
mkdir -p runs
uv run helia index configs/demo.yaml > runs/demo-index.json
uv run helia estimate configs/demo.yaml
```

PowerShell: `New-Item -ItemType Directory -Force runs | Out-Null`, then
`uv run helia index configs/demo.yaml | Out-File -Encoding utf8 runs/demo-index.json`. Windows PowerShell 5.1
writes `>` redirects as UTF-16, so use `Out-File -Encoding utf8` there.

`index` prints the parsed repository index (files, functions, classes, tests) as JSON; the output is
long, so write it to a file. `estimate` prints call count, cost cap and a time estimate. Both are offline.

### 3.2 Run the experiment

```sh
uv run helia run configs/demo.yaml
```

The last line is the run directory, for example `runs/3ea2673c9d4ea0ae`. The name is the first 16
hex characters of an identity hash over the configuration, the target contents and the implementation.
Your name will match this one only if your inputs are identical.

Running the same command again resumes the same run. Completed arms are kept, not regenerated
(verified: a second run printed the same run directory).

### 3.3 Read the run

```text
runs/<run-id>/
  manifest.json          identity, config, target and Helia Git provenance, image, synthetic flag
  events.jsonl           lifecycle events (run_started, ...), no prompts, keys or exception bodies
  index.json             repository index used by the run
  report.md              human-readable report; begins with the SYNTHETIC banner
  report.html            the same report as HTML
  learning-curves.svg    mean unique failures and score by round
  metrics.csv            one row per arm and seed
  arm-summary.json       per-arm summary with confidence intervals
  hypotheses.json        H1 to H5 verdicts (all "synthetic data; no research conclusion")
  seed-N/mutants.json    sampled mutants, split into feedback and held-out
  seed-N/<arm>/
    complete.json        final metrics for the arm; its presence marks the arm finished
    generated.json       accepted generated tests
    heldout-results.json per-mutant held-out outcomes
    metrics.json         coverage, kills, timeouts, costs
    policy.json          bandit and policy state
    llm-ledger.json      each reserved and actual LLM call
    round-N/             prompts, responses and rejections per round
    triage/              bug-lead records and standalone repro files (real runs only)
```

Open the report:

```sh
uv run helia report runs/<run-id>
```

This regenerates `report.md` and `report.html` from the saved data and prints the path.

Useful checks:

- `report.md` begins with `SYNTHETIC DEMO - NOT RESEARCH EVIDENCE`.
- `hypotheses.json` shows `"verdict": "synthetic data; no research conclusion"` for every hypothesis.
- `manifest.json` has `"synthetic": true`. Synthetic runs are refused by `bugcheck` and by
  `aggregate` when mixed with measured runs.

### 3.4 Plot (optional, needs the plots extra)

```sh
uv sync --frozen --extra dev --extra plots
uv run helia plot runs/<run-id>
```

This writes `learning-curves.png` next to the SVG. Without the extra, `helia plot` fails with
`No module named 'matplotlib'`; the SVG in the report is always produced.

### 3.5 Aggregate across repositories

```sh
uv run helia aggregate runs/demo-aggregate runs/<run-id>
```

This writes `aggregate.json` and `aggregate.md` in `runs/demo-aggregate`. Every verdict reads
`synthetic data; no research conclusion`, and every difference is `-`. The demo has 3 seeds, but
aggregation needs at least 5 paired seeds (`MIN_SEEDS = 5`), and pooling needs two or more repositories.
The demo has one repository and three seeds, so this output checks the pipeline only.

Give `aggregate` a specific run folder, or a runs folder you control. It takes every
`*/manifest.json` inside a directory it is given. The demo `runs/` folder also contains older
experiments; pointing `aggregate` at it can trigger the duplicate-result error.

---

## Stage 4. Target preparation (network, no spend)

Helia evaluates three pure-Python repositories, each pinned to a commit in `targets/lock.json`:

| Name | Version | Commit | Licence (expected) | Source directory |
| --- | --- | --- | --- | --- |
| cachetools | v5.5.2 | `c403f9f` | MIT | `src/cachetools` |
| toolz | 1.0.0 | `07f30a9` | BSD-3-Clause | `toolz` |
| tabulate | v0.9.0 | `bf58e37` | MIT | `tabulate` |

### 4.1 Clone the pinned targets

```sh
uv run python scripts/prepare_targets.py
```

Each target is cloned into `targets/checkouts/<name>` and checked out at its pinned commit. The
script never imports or runs target code. If a checkout exists at a different commit, it stops and
changes nothing. Existing matching checkouts are skipped.

### 4.2 Static audit (read-only)

```sh
uv run python scripts/audit_targets.py
```

This records the licence text, the source-line count (the SRS range is 1,000 to 10,000 lines) and
the indexed file and region counts in `targets/static-audit.json`. It reads files without importing them.

### 4.3 Docker qualification

```sh
uv run python scripts/qualify_targets.py
```

Each target's original suite runs three times in fresh containers. A target qualifies only if all
three runs pass within 60 seconds. The results go to `targets/runtime-audit.json`. The script exits
with status 1 if any target fails.

Observed on 2026-12-06 with `helia-runner:local`:

| Target | Pass | Run times (s) |
| --- | --- | --- |
| cachetools | 3 of 3 | 5.3, 5.0, 4.8 |
| toolz | 3 of 3 | 6.8, 7.0, 6.9 |
| tabulate | 3 of 3 | 15.5, 14.2, 14.3 |

All three qualified (exit status 0).

---

## Stage 5. Historical bug check (network, no spend)

The Toolz fix for `merge_with` (commit `c696ac6`) is the only curated historical bug. The check shows
that a test which passes on the fixed code fails once the fix is reverted.

```sh
uv run python scripts/prepare_history.py
uv run helia verify-fix configs/history-toolz.yaml c696ac6f3c2962b370fe8dda78c64cf2564e1457 targets/history/toolz-merge-with.json --output targets/history/toolz-merge-with-evidence.json
uv run python scripts/check_history.py
```

1. `prepare_history.py` clones Toolz into `targets/checkouts/toolz-history` at the fix commit.
2. `verify-fix` requires that checkout to be clean and at the fix commit. It runs the generated
   test file on the fixed code, then reverse-applies the fix to a temporary copy and runs it again.
   The fixed code must pass and the reverted code must fail, both stably over `reruns` attempts.
3. `check_history.py` fails unless the evidence record is confirmed.

Expected last line: `Toolz historical bug confirmed by stable differential test`. Confirmed on
2026-12-06.

---

## Stage 6. Estimate and dry-run the pilot (free)

Before any money is spent, check the pilot configuration:

```sh
uv run helia estimate configs/pilot-toolz.yaml
uv run helia run configs/pilot-toolz.yaml --dry-run
```

`estimate` reports, for this check: 4 arm-seed runs, 30 generation calls at most, a `$15` API spend
cap, and 3,502 planned test jobs. The time figure is a timeout-based planning estimate, not a
prediction. `--dry-run` validates the configuration against the real toolz checkout and prints it.
Neither command makes a call or starts Docker.

---

## Stage 7. Set up paid access (gated)

Do not start this stage until spend has been approved.

PowerShell (session only; do not store the key in a file or commit it):

```powershell
$env:ANTHROPIC_API_KEY = "<key>"
uv run helia doctor            # "api_key_set": true
```

bash:

```sh
export ANTHROPIC_API_KEY="<key>"
uv run helia doctor
```

Remove it when finished:

```powershell
Remove-Item Env:ANTHROPIC_API_KEY
```

```sh
unset ANTHROPIC_API_KEY
```

A live model call needs three conditions, all true at once:

1. the key in the environment,
2. the `--live` flag, and
3. `replay_only: false` in the config.

The key and flag alone are not enough. The controller computes replay mode as
`replay_only or (docker and not live)`, so `replay_only: true` replays from the cache even with
`--live`. The pilot config sets `replay_only: false`. The three campaign configs currently set
`replay_only: true`; see Stage 10. Without `--live`, a Docker-backed run replays only and fails with
`Replay cache miss` if an entry is absent. If the key is missing, `AnthropicProvider.complete` raises
`Paid requests require --live and ANTHROPIC_API_KEY`.

---

## Stage 8. Live pilot: one seed on toolz (paid, gated)

The pilot checks cost per call, truncation, and the share of valid tests before the campaign.
It is not research evidence: one seed, no freeze tag and no CoverUp arm.

```sh
uv run helia run configs/pilot-toolz.yaml --live
uv run helia report runs/<run-id>
```

`run_id` is printed by the run; the run directory is `runs/<run-id>`.

Budget, from `configs/pilot-toolz.yaml`:

- `max_calls: 10` per generating arm, and `budget_usd: 5` per arm.
- `run_budget_usd: 15`, which covers all three generating arms (guided, one-shot, random) in one run.
- `max_tokens: 16000`, because thinking shares the token budget.
- Prices `$4` and `$20` per million input and output tokens, for `claude-opus-5-5`.

Afterwards, check:

1. `seed-0/<arm>/llm-ledger.json`: actual spend per call, compared with the reservation.
2. `round-N/rejected.json` files with `Response stopped early: max_tokens`. If they are common,
   raise `max_tokens` (the limit is 32,768) and repeat the budget arithmetic in the
   [Phase 3 record](phase3-generators.md).
3. Valid-test rate per arm in `report.md`.

Rerunning the same command resumes unfinished rounds from cache without repeating paid calls.
If it is refused, see [Troubleshooting](#troubleshooting).

---

## Stage 9. CoverUp bundles (paid, manual, gated)

Helia does not launch CoverUp. Its upstream CLI has no monetary spend cap (decision A1), so the
operator runs it and records the cost. Follow the full procedure in
[the Phase 3 record](phase3-generators.md#coverup-bundles-manual-procedure). In short, for each seed and target:

1. Use a separate API key with a spend limit, and stop by hand at 10 requests.
2. Copy the pinned target checkout to a scratch folder, so CoverUp does not write into the clean checkout.
3. Run the pinned CoverUp version with model `claude-opus-5-5`.
4. Record the billed cost and request count from the Console.
5. Package the result:

```sh
uv run python scripts/package_coverup.py targets/checkouts/toolz <copy>/tests targets/coverup/toolz --seed 0 --model claude-opus-5-5 --coverup-version <version> --cost-usd <cost> --calls <n>
```

`load_coverup` rejects a bundle whose target hash, seed or model differs from the experiment, or
whose cost or call count exceeds the arm budget. Until bundles exist, the `coverup` arm fails for
each tuple and the other arms are unaffected.

---

## Stage 10. Freeze the code and configuration (before the campaign)

Live experiment configs set `require_tag: true`, so a live run starts only from a tagged, clean state:

1. Decide the Phase 5 items in the [remaining-work table](implementation-status.md#remaining-work-and-phase-mapping-2026-12-06). Steps 17 and 18 change
   `src/`, which changes the implementation hash.
2. **Decide the campaign's `replay_only` value.** The three campaign configs
   (`configs/experiment.yaml`, `experiment-toolz.yaml`, `experiment-tabulate.yaml`) set
   `replay_only: true`, which blocks live generation even with `--live` (Stage 7). Setting it to
   `false` is a spend-enabling change, so it needs owner approval. It also changes the config and
   therefore run identity, so make it before tagging and before any campaign run. Check the result with
   `uv run helia estimate configs/experiment-toolz.yaml`: `api_spend_cap_usd` is `0` while
   `replay_only` is true, and it should show the cap once the value is `false`.
3. Confirm the Helia tree and each target are clean (the `replay_only` change in step 2 must already be committed):

   ```sh
   git status --porcelain                                     # must print nothing
   git -C targets/checkouts/cachetools status --porcelain     # must print nothing
   git -C targets/checkouts/toolz status --porcelain
   git -C targets/checkouts/tabulate status --porcelain
   ```

4. Tag the final commit:

   ```sh
   git tag v1.0-freeze
   ```

5. Check that the tag resolves to `HEAD`: `git describe --exact-match --tags HEAD`.

Any later commit, including a documentation commit, must be tagged before a live run will start,
because the tag must be on `HEAD`. Pilot runs can use an untagged tree (`require_tag: false`), but
campaign runs cannot.

---

## Stage 11. Full campaign: 3 targets x 5 arms x 10 seeds (paid, gated)

```sh
uv run helia experiment configs/experiment.yaml configs/experiment-toolz.yaml configs/experiment-tabulate.yaml --live
```

What happens:

- The matrix expands every config into repository, arm and seed tuples. Each tuple gets its own run
  folder under `runs/campaign` and its own `$5` cap (`budget_usd`).
- The command prints one JSON line per tuple: `{"arm": ..., "seed": ..., "run_dir": ...}`, or an
  `error` field if that tuple failed.
- The command exits with status **1** if any tuple fails. Until the CoverUp bundles exist, every
  `coverup` tuple fails, so the command exits 1 even when all other arms succeed. This is expected.
- Interrupting with Ctrl+C exits with status 130. Rerun the same command to resume. Completed tuples
  are kept.

Cost: each generating tuple is capped at about $4.20 (10 calls at the worst-case reservation). With
30 generating tuples per target, the worst case is about $126 per target and about $378 for all three.
Actual spend should be lower; use the pilot's measured cost per call to refine the estimate.

If a rerun reports a duplicate result, a stale tuple folder from an earlier configuration is
present. The error names it; remove that folder only after confirming it is not wanted.

---

## Stage 12. Aggregate, report and interpret (no spend)

```sh
uv run helia aggregate runs/campaign-summary runs/campaign
```

Outputs `runs/campaign-summary/aggregate.json` and `aggregate.md`.

- Pooled differences average repositories within each seed. Holm correction is applied within each
  family of hypotheses. A pooled verdict needs an interval that excludes zero and a Holm p below 0.05.
- Per-repository tables are exploratory.
- Synthetic and measured runs are never pooled. A repository, arm and seed that appears twice is an error.
- H2 and H4 need the per-round trajectories and policy histories, not only the headline verdict.

Read the [threats to validity](threats-to-validity.md) before drawing any conclusion, and update
that document with the measured numbers. Do not claim superiority or real-world bugs from a
single run.

---

## Stage 13. Confirm bug leads and curate historical fixes (manual)

Automatic triage is conservative. Each run writes, per arm:

- `triage/<lead-id>.json`: the classification and its evidence,
- `triage/test_repro_<lead-id>.py`: a standalone repro, for leads the triage marks `bug_lead`.

A bug lead is only a lead. Confirm it by hand: read the failing test, the original code and the
failure, and check that the failure is a real defect and not a flaky or environment issue.

To test a historical fix for another target, use `bugcheck` on a clean checkout at the fix commit,
after generating against that tree:

```sh
uv run helia bugcheck <config> <fix-commit> runs/<run-id> --output bugcheck.json
```

`bugcheck` refuses synthetic runs and runs whose target tree differs from the config's repository. It
then calls `verify-fix` for each completed arm. Curating more fixes needs manual research on each
target's history, and it is not done.

---

## Command reference

| Command | Purpose | Spends money |
| --- | --- | --- |
| `helia doctor` | Checks Docker, dependencies, the key's presence and disk space. Never prints the key. | No |
| `helia index CONFIG` | Prints the repository index as JSON | No |
| `helia estimate CONFIG` | Offline call, cost-cap and time estimate | No |
| `helia run CONFIG [--run-id N] [--live \| --dry-run]` | One experiment; prints the run directory. Without `--live`, Docker configs replay cache only. | Only with `--live` |
| `helia experiment CONFIG [CONFIG ...] [--live]` | Repository x arm x seed matrix; prints one JSON line per tuple | Only with `--live` |
| `helia report RUN_DIR` | Rebuilds `report.md` and `report.html` | No |
| `helia plot RUN_DIR` | Writes PNG learning curves (needs the `plots` extra) | No |
| `helia aggregate OUT RUN_DIR [RUN_DIR ...]` | Pools finished runs across repositories | No |
| `helia verify-fix CONFIG COMMIT GENERATED.json [--output F]` | Differential check of one generated-test file against a fix | No |
| `helia bugcheck CONFIG COMMIT RUN_DIR [--output F]` | Differential check of every completed arm in a run | No |
| `helia sensitivity CONFIG [--exploration V ...] [--kill-weight V ...]` | Runs sweeps over the policy parameters. It never passes `--live`, so Docker configs replay cache only. | No |
| `helia schemas [OUT_DIR]` | Writes JSON Schemas for the data contracts | No |

`helia` is installed as a console script; prefix each command with `uv run` to use the project
environment.

---

## Troubleshooting

| Message or symptom | Cause | Fix |
| --- | --- | --- |
| `Docker engine unavailable; start Docker Desktop/Engine` (doctor) | Engine not running | Start Docker Desktop and wait for it to finish starting |
| `Repository does not exist: ...` | Targets not cloned | Run Stage 4.1 |
| `Existing checkout differs: ...; left unchanged` | A checkout is at another commit | Inspect it; move it aside or restore the pinned commit yourself. The script will not overwrite it. |
| `Resume refused: configuration or target contents changed` | The config, target files or Helia implementation changed since the run | Use a new `--run-id`, or restore the inputs. Do not edit the manifest. |
| `Resume refused: runner image changed` | Image was rebuilt with a different ID | Rebuild to the same image, or start a new run |
| `Experiments require a clean tagged Helia checkout and clean pinned target` | `require_tag` is true and HEAD is untagged or dirty | Stage 10. Pilot configs set `require_tag: false`. |
| `Paid requests require --live and ANTHROPIC_API_KEY` | Live call without the flag or key | Stage 7 |
| `Replay cache miss: ...` | A run is replaying and needs a response that was never cached. This happens without `--live`, or with `--live` when the config has `replay_only: true`. | Without `--live`, add it with the key. With `--live`, set `replay_only: false` in the config (owner approval; Stage 10). |
| Live campaign replays and spends nothing (`api_spend_cap_usd: 0` in `estimate`) | `replay_only: true` in the config | Same as above: Stage 10 step 2 |
| `Run is locked; owner not verified dead` | Another process holds the run lock, or a crash left a lock whose owner cannot be verified | Confirm no Helia process is running. Helia reclaims only locks whose owner it can verify as dead on the same host. Otherwise investigate manually. |
| `Lock acquisition in progress or interrupted` | A previous acquisition did not finish | Wait for the other process; if none is running, investigate the lock file before removing it |
| `run_id must be a single directory name` | `--run-id` contains a path | Use a plain name |
| `Synthetic generated suites cannot establish historical bug findings` | `bugcheck` on a demo run | Use a measured run |
| `Refusing to aggregate synthetic and measured runs together` | Mixed inputs | Aggregate separately |
| `Duplicate result: ...` | The same repository, arm and seed appears in two runs | Remove the stale folder after confirming it is not wanted |
| `No module named 'matplotlib'` | `helia plot` without the plots extra | `uv sync --frozen --extra dev --extra plots` |
| Matrix exits 1 with `coverup` errors | CoverUp bundles missing | Expected until Stage 9 is done; other tuples still complete |
| `Container job failed: ...` | The Docker job exited with an error; the message ends with the container's stderr | Read the stderr tail, then check Docker Desktop resources and rerun the same command |

---

## Cleaning up

- `runs/` is gitignored, but its contents are evidence. Delete only demo or pilot folders you no
  longer need.
- `.helia-cache/` holds paid responses. Deleting it means a live rerun will pay again for those
  calls. Do not delete it during a campaign.
- `targets/checkouts/`, `targets/runtime-audit.json` and `targets/history/*-evidence.json` are
  regenerated by the scripts above and are gitignored.

## Devcontainer (not verified by this guide)

`.devcontainer/devcontainer.json` provides Python 3.12, Docker outside of Docker, and
`uv sync --extra dev` on creation. It was not tested for this guide. Stages 2 to 5 should work
inside it, but check Docker access before relying on it.
