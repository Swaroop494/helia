# Helia

[![CI](https://github.com/Swaroop494/helia/actions/workflows/ci.yml/badge.svg)](https://github.com/Swaroop494/helia/actions/workflows/ci.yml)

Helia is a research prototype that generates pytest tests for Python repositories and
measures how well those tests detect faults. It uses mutation testing and test feedback to
guide generation, then scores the result on a held-out set of mutants that the generator
never sees.

> **Status: no research results yet.** The pipeline is built and verified with fake
> components and with real Docker-isolated target runs. The live model pilot, the CoverUp
> bundles and the three-repository campaign have **not** been run. Output from the synthetic
> demo, or from any fake-mode run, is not evidence for any hypothesis. See [Status](#status).

## Contents

- [Overview](#overview)
- [Key concepts](#key-concepts)
- [How an experiment works](#how-an-experiment-works)
- [Experiment arms](#experiment-arms)
- [Hypotheses and metrics](#hypotheses-and-metrics)
- [Safety, isolation and cost controls](#safety-isolation-and-cost-controls)
- [Architecture](#architecture)
- [Requirements](#requirements)
- [Installation](#installation)
- [Quick start](#quick-start)
- [Docker runner](#docker-runner)
- [Target repositories](#target-repositories)
- [Configuration reference](#configuration-reference)
- [Command reference](#command-reference)
- [Outputs and artifacts](#outputs-and-artifacts)
- [Live provider and CoverUp bundles](#live-provider-and-coverup-bundles)
- [Reproducibility and resumption](#reproducibility-and-resumption)
- [Testing, quality and CI](#testing-quality-and-ci)
- [Status](#status)
- [Limitations](#limitations)
- [Repository layout](#repository-layout)
- [Documentation](#documentation)
- [Development](#development)
- [Governance and licence](#governance-and-licence)
- [References](#references)

---

## Overview

Helia answers one question: **when an LLM writes tests for a Python repository, does
failure-guided generation find more faults than the existing suite, a one-shot LLM, or a
random ablation of its own policy, at the same budget?**

To answer it, Helia:

1. Indexes the repository statically (no target code is imported on the controller).
2. Samples mutants with Cosmic Ray, deterministically per seed, and splits them into a
   **feedback** group and a **held-out** group.
3. Runs the repository's existing suite to confirm it passes repeatedly. A run cannot be
   scored if the original suite is unstable.
4. Lets each generation arm propose tests in budgeted rounds. Generated tests are validated,
   executed against the feedback mutants, and their failures summarized for the next round.
5. Stops generation, then evaluates the held-out mutants once and writes metrics, reports and
   evidence.

Held-out outcomes never feed back into generation or policy. Timeouts, collection errors,
infrastructure errors, invalid mutants and tests without relevant coverage are reported
separately and are **not** counted as kills.

Helia is built to be trustworthy as an experiment rather than fast or general. Its design
priorities, in order, are: isolation of target code, honest accounting of cost and failures,
reproducible and resumable runs, and conservative claims.

## Key concepts

| Term | Meaning |
| --- | --- |
| **Mutant** | A small, deliberate change to source code (for example an operator swap). Cosmic Ray creates mutants; Helia samples them. |
| **Kill** | A mutant that makes at least one test fail that passes on the original code. Timeouts and infrastructure errors are not kills. |
| **Feedback mutants** | Mutants visible to the generator through failure summaries. They guide choices. |
| **Held-out mutants** | Mutants used only for final scoring, after generation ends. Disjoint from feedback mutants, shared across arms for each seed. |
| **Region** | A unit of the repository (a function, method or class) that the policy chooses as the generation target. |
| **Category** | A kind of test to request: `boundary`, `type`, `state`, `exception` or `logic`. A bandit chooses categories. |
| **Round** | One generation attempt: a prompt, an LLM reply, validation and execution. Each generating arm has a fixed number of rounds. |
| **Bug lead** | A stable failure on the original code that triage could not explain as flaky, invalid or infrastructure. A lead is not a confirmed bug until checked by hand. |
| **Synthetic run** | A run made with fake components. Always marked, never pooled with measured runs, and never a research conclusion. |
| **Tuple** | One repository, arm and seed combination. The campaign runs many tuples, each in its own folder. |

## How an experiment works

```text
 index repo (static, AST)
        |
 Cosmic Ray mutants --> deterministic sample per seed
        |                 |                        |
        |          feedback mutants          held-out mutants (sealed)
        v                 |                        |
 baseline: original suite must pass repeatedly    |
        |                                          |
 generation rounds (per arm, budgeted)             |
   prompt -> LLM -> validate -> run in Docker      |
   failures summarized -> policy chooses next       |
        |                                          |
 generation ends ----------------------------------> evaluate held-out once
        |
 metrics, reports, evidence, cost ledgers
```

Per round, a generating arm:

1. Chooses a **region** (by coverage and surviving feedback mutants; random in the random arms)
   and a **category** (by a UCB bandit shared across regions; random in the random arms).
2. Builds a prompt from the original target source, sanitized failure categories and test
   identifiers, neighbouring code, example tests and fixtures, all within a character budget.
   Observations are ordered so the target region's failures appear first. No mutant source,
   diff or rewritten assertion reaches the model.
3. Calls the model through a budget-checked, cached client, and rejects replies that were
   truncated (`max_tokens`) or refused.
4. Validates the generated module: syntax, relative paths only, no overwriting of repository
   files, no duplicate of an accepted test, and at least one assertion inside a candidate test.
5. Runs the accepted tests in fresh Docker containers, against feedback mutants and coverage.
6. Records a reward from new kills, coverage, new failure signatures, minus the cost of the
   round, and updates the policy.

## Experiment arms

| Arm | Feedback | Choices | Purpose |
| --- | --- | --- | --- |
| `repo` | none | none | Measures the repository's existing suite. The baseline. |
| `one-shot` | none | random region and category | Independent LLM generation without feedback. |
| `guided` | yes | policy: coverage and surviving mutants for regions, shared UCB bandit for categories | The method under test. |
| `random` | yes | random region and category | Ablation: same feedback as `guided`, random choices. Isolates the policy. |
| `coverup` | external | external | Imports a separately produced, metered CoverUp bundle and validates its tests through Helia. |

`one-shot` and `random` draw the same region and category sequence for a given seed, so they
are paired by design. They differ once feedback exists. Arms share the same configuration,
held-out split, validation and scoring code.

## Hypotheses and metrics

The Software Requirements Specification (SRS) defines five hypotheses. Verdicts are produced
only from measured runs, and only when the evidence supports them.

| Hypothesis | Question | Metrics (names in `aggregate.md`) |
| --- | --- | --- |
| H1 | Does guided generation beat the existing suite and one-shot generation on held-out mutation score? | `H1_guided_vs_repo`, `H1_guided_vs_one_shot` |
| H2 | Does guided generation discover more unique failure signatures per round? | `H2_failure_discovery_auc` |
| H3 | Does guided generation gain more coverage? | `H3_coverage` |
| H4 | Does feedback-driven choice beat random choice at the same feedback? | `H4_guided_vs_random_score`, `H4_guided_vs_random_late_reward` |
| H5 | Does guided generation kill more held-out mutants per dollar than CoverUp? | `H5_kills_per_dollar` |

Reported quantities include held-out mutation score, valid-test rate (accepted tests as a
share of generated tests), cost per held-out kill, timeouts and infrastructure counts (kept
in the denominator, never counted as kills), and per-round trajectories. Undefined rates are
shown as unavailable rather than as zero or infinity. Intervals are bootstrap estimates across
seeds. Comparisons are paired by seed. Seven hypotheses per family are corrected with Holm's
method.

The formal definitions are in [docs/srs-v2.md](docs/srs-v2.md). The known threats to these
measures are listed in [docs/threats-to-validity.md](docs/threats-to-validity.md).

## Safety, isolation and cost controls

**Feedback isolation.** Held-out mutants are sampled before any arm starts, shared across arms
for each seed, and evaluated only after generation ends. The analyser rejects held-out records.
([ADR 0001](docs/adr/0001-evaluation-boundary.md).)

**Execution boundary.** Target imports, mutations and tests run only inside disposable Docker
containers. Each job gets a fresh container. The controller never runs target code, and there is
no host fallback: a missing Docker engine is an explicit error.

Every job container is started with:

- no network (`--network=none`),
- a read-only root filesystem, with 128 MB `/tmp` and 512 MB `/work` tmpfs mounts,
- a non-root user (`65534:65534`),
- all Linux capabilities dropped and `no-new-privileges`,
- 128 processes, 1 GB memory by default and one CPU,
- a per-job timeout (`timeout_s`).

Only a repository snapshot and a disposable output directory are mounted. The
[Docker integration test](tests/test_docker_integration.py) checks these settings with real
containers. Docker protects against ordinary test code; it is not a guarantee against
kernel exploits or hostile hardware.

**Live calls need three conditions.** A paid request requires the `--live` flag, the
`ANTHROPIC_API_KEY` environment variable, **and** `replay_only: false` in the configuration. With
`replay_only: true` (the default), a run replays
cached responses even with `--live`, and fails on any cache miss. Without `--live`, a Docker-backed
run also replays only. `helia doctor` reports whether the key is present without printing it.
The pilot and campaign configs set `replay_only: false`.

**Budgets are reserved before spending.** Each generating arm has a dollar cap (`budget_usd`)
and a call cap (`max_calls`). Each request reserves its worst-case cost before it is sent. A run
has a total cap (`run_budget_usd`) across arms and seeds. Retries of transient failures take
fresh reservations. A matrix creates separate run folders with separate caps, so its maximum
possible spend is the sum of those caps. `helia estimate` computes the cap offline before a run.

**Original-suite gate.** The controller evaluates mutants only after the target's original suite
passes repeatedly. The qualification script separately checks each target's runtime (Stage 4 of the
execution guide).

**Provider limits.** Helia enforces its own reservations. It cannot see or limit a provider
account's spending beyond them. Configure account-level limits separately.

## Architecture

Helia is a Python package with a command-line interface, a set of data contracts, and a
Docker worker. Its code is organized by responsibility:

```text
CLI and configuration (src/helia/cli.py, controller/config.py)
  -> controller: orchestration, arms, resume, locks, events
      -> repository index and mutant sampler (repo_index, mutants)
      -> policy: region choice, UCB category bandit, rewards (policy)
      -> generator: prompt budget, reply validation (generator)
      -> LLM client: cache, budget, provider (llm)
      -> executor: Docker slots, pytest worker and plugin (executor)
      -> analysis: kills, failure taxonomy, triage, bugcheck (analysis)
      -> baselines: CoverUp bundle importer (baselines)
      -> reports: Markdown, HTML, SVG, aggregation (controller/report, aggregate)
contracts/   versioned Pydantic models and generated JSON Schemas
docker/      runner image definition
scripts/     target preparation, audit, qualification and historical checks
```

| Package | Responsibility |
| --- | --- |
| `helia.cli` | Command-line entry points |
| `helia.controller` | Configuration, run orchestration, matrices, resume, reports, aggregation |
| `helia.repo_index` | Static AST index of files, functions, classes, fixtures and tests; test selection |
| `helia.mutants` | Cosmic Ray sessions, stable mutant identities, seeded capped sampling, held-out split |
| `helia.policy` | Region priority, UCB category bandit, configurable rewards, exported history |
| `helia.generator` | Prompt construction within a budget, reply validation and deduplication |
| `helia.llm` | Anthropic provider, response cache, budget reservations, `BudgetExceeded` |
| `helia.executor` | Docker executor, container settings, pytest worker and Helia plugin |
| `helia.analysis` | Kill decisions, failure taxonomy and signatures, triage, minimisation, historical checks |
| `helia.baselines` | Validated CoverUp bundle loading and packaging |
| `helia.fakes` | Deterministic fake LLM and executor, used only for synthetic runs |
| `helia.diagnostics` | `doctor` and structured lifecycle events |
| `helia.locking` | Run locks with conservative reclamation |
| `contracts` | Data contracts (`Mutant`, `ExecResult`, `RepoIndex`, `Failure`, `BugLead`, `LLMResponse`, `Metrics`) |

Source files, contracts and `uv.lock` define the implementation hash. Any change to them
changes the identity of new runs.

## Requirements

- **Python 3.12** is the reference version. `pyproject.toml` accepts 3.11 through 3.14.
- **[uv](https://docs.astral.sh/uv/)** to manage the environment. CI pins 0.7.13.
- **Git** on `PATH`, for target clones and provenance metadata.
- **Docker** for any target test execution: Docker Desktop with the WSL 2 backend on Windows,
  or Docker Engine on Linux. Fake-mode runs need no Docker.
- An **Anthropic API key** only for live generation (stages 7 to 11 of the execution guide).
- Enough disk space for target checkouts, caches and run folders. `helia doctor` requires at least 1 GiB free.

Tested on Windows 11 with Docker Desktop 29.10.1 and on Linux GitHub Actions runners.

## Installation

```sh
git clone https://github.com/Swaroop494/helia.git
cd helia
uv sync --frozen --extra dev
```

`uv.lock` is the resolved dependency source. `--frozen` installs exactly what it records.
Optional extras:

| Extra | Adds | Needed for |
| --- | --- | --- |
| `dev` | ruff, mypy, pytest-cov, PyYAML stubs | Development and CI |
| `plots` | matplotlib | `helia plot` PNG output |
| `coverup` | the CoverUp package | Running CoverUp yourself for bundles. Helia does not import it. |
| `targets` | numpy <2, pandas, wcwidth | Target test dependencies; installed in the runner image |

## Quick start

These commands need no API key, no network access and no Docker. They use fake components and
produce a synthetic report.

```sh
uv run pytest -q
uv run helia doctor
uv run helia run configs/demo.yaml
```

The last command prints a run directory such as `runs/<run-id>`. Open `report.md` in that folder.
It begins with `SYNTHETIC DEMO - NOT RESEARCH EVIDENCE`.

To see a saved run in the browser, including a step-by-step replay, start the
[dashboard](helia_dashboard/README.md):

```sh
uv run python -m helia_dashboard --open
```

For the complete walkthrough, including Docker, target qualification, the pilot, the campaign
and aggregation, read the **[execution guide](docs/execution-guide.md)**.

## Docker runner

Every target test job runs in the image defined by [docker/Dockerfile](docker/Dockerfile):

```sh
docker build -f docker/Dockerfile -t helia-runner:local .
```

The image starts from `python:3.12.10-slim`, installs `requirements.lock` with
`pip install --require-hashes` (so every package is hash-pinned, including the tabulate extras),
copies the worker files, and runs as user `65534:65534` in `/work`. Target dependencies are
installed at build time. No package is installed while tests run.

Verify the image with the Docker integration test:

```sh
HELIA_DOCKER_IMAGE=helia-runner:local uv run pytest -q tests/test_docker_integration.py
```

PowerShell: `$env:HELIA_DOCKER_IMAGE = "helia-runner:local"` before the same command.

To regenerate the hash-pinned lock after changing dependencies:

```sh
uv export --frozen --no-dev --no-emit-project --extra targets -o requirements.lock
```

Configs use `helia-runner:local`. CI builds the same image as `helia-runner:ci` and `helia-runner:local`.

## Target repositories

Three pure-Python repositories are pinned in [targets/lock.json](targets/lock.json):

| Repository | Version | Commit | Licence | Source | Status |
| --- | --- | --- | --- | --- | --- |
| [cachetools](https://github.com/tkem/cachetools) | v5.5.2 | `c403f9f` | MIT | `src/cachetools` | Qualified in Docker (3 of 3 runs passed, about 5 s each) |
| [toolz](https://github.com/pytoolz/toolz) | 1.0.0 | `07f30a9` | BSD-3-Clause | `toolz` | Qualified in Docker (3 of 3 runs passed, about 7 s each) |
| [tabulate](https://github.com/astanin/python-tabulate) | v0.9.0 | `bf58e37` | MIT | `tabulate` | Qualified in Docker (3 of 3 runs passed, about 15 s each) |

Qualification results are from 2026-12-06 on Windows Docker Desktop. The SRS asks for targets of
roughly 1,000 to 10,000 source lines; the static audit checks this range.

Targets are never imported on the controller. `scripts/prepare_targets.py` clones them at their
pinned commits and refuses to overwrite a checkout at a different commit. The historical-fix
target for Toolz is pinned separately in [scripts/prepare_history.py](scripts/prepare_history.py).

## Configuration reference

Configurations are strict YAML documents validated by Pydantic. Unknown keys are rejected.
Relative paths resolve from the directory of the configuration file. The current contract version
is `schema_version: 3`.

| Key | Type | Default | Meaning and constraints |
| --- | --- | --- | --- |
| `repo` | path | required | Pinned target checkout. Must exist. |
| `source_dirs` | list of relative paths | `[src]` | Directories whose Python files are mutated. No absolute paths, `..`, colons, or leading `-`. No duplicates. |
| `tests` | list of relative paths | `[tests]` | The repository's original test directories. |
| `image` | string | `helia-runner:local` | Docker image for test jobs. |
| `backend` | `docker` or `fake` | `docker` | `fake` produces synthetic runs only. |
| `arms` | list | `[repo, one-shot, guided, coverup]` | Any of `repo`, `one-shot`, `guided`, `random`, `coverup`. No duplicates. |
| `seeds` | list of integers | `0` to `9` | Unique unsigned 32-bit integers. |
| `rounds` | integer | `10` | 1 to 10,000 generation rounds per generating arm. |
| `mutant_budget` | integer | `100` | 2 to 100,000 sampled mutants. |
| `per_file` | integer | `25` | At least 1. Maximum sampled mutants per source file. |
| `heldout_fraction` | float | `0.3` | Greater than 0 and less than 1. Fraction of sampled mutants held out. |
| `timeout_s` | float | `60` | Greater than 0 and at most 3,600. Timeout per test job. |
| `workers` | integer | `2` | 1 to 32 parallel Docker slots. |
| `reruns` | integer | `3` | 2 to 20. Repetitions for stability checks. |
| `max_calls` | integer | `10` | At least 1 model call per generating arm. |
| `max_tokens` | integer | `2048` | 128 to 32,768 per request. Thinking shares this budget for current Claude models. |
| `budget_usd` | float | `5` | At least 0. Dollar cap per generating arm. |
| `run_budget_usd` | float | `5` | At least 0. Dollar cap across all arms and seeds in one run. |
| `model` | string | empty | Model identifier. Required for generating arms with the `docker` backend. |
| `input_per_million` | float | `0` | Input price per million tokens. Must be above 0 for generating arms. |
| `output_per_million` | float | `0` | Output price per million tokens. Must be above 0 for generating arms. |
| `replay_only` | boolean | `true` | When true, the run replays from the cache only: cache misses are errors, and live calls are blocked even with `--live`. The pilot sets `false`. The pilot and campaign configs set `false`. |
| `cache` | path | `.helia-cache` | Response cache, shared across runs. |
| `runs` | path | `runs` | Output root for run folders. |
| `exploration` | float | `0.15` | 0 to 1. Exploration term in the policy's choice rules, including the UCB category bandit. |
| `coverage_weight`, `alive_weight` | float | `1` | At least 0. Region priority weights for coverage and surviving mutants. |
| `reward_kills` | float | `1` | At least 0. Reward per new kill. |
| `reward_coverage` | float | `1` | At least 0. Reward per unit of new coverage. |
| `reward_failures` | float | `0.1` | At least 0. Reward per new failure signature. |
| `reward_cost` | float | `0.1` | At least 0. Penalty per dollar spent in the round. |
| `coverup_bundle` | path | none | Folder of `seed-N.json` bundles. Required for the `coverup` arm with the `docker` backend. |
| `require_tag` | boolean | `true` | Live runs require HEAD to carry a tag, a clean Helia tree and a clean target. |
| `triage_judge` | boolean | `false` | Enables a budgeted LLM judge in triage. |
| `minimize_leads` | boolean | `true` | Reduces each bug lead to the smallest module that still reproduces it. |

Reward for a round:
`reward_kills x new kills + reward_coverage x new coverage + reward_failures x new signatures - reward_cost x dollars`.

Example configurations:

| File | Purpose |
| --- | --- |
| [configs/demo.yaml](configs/demo.yaml) | Synthetic run with fake components. Free, offline. |
| [configs/pilot-toolz.yaml](configs/pilot-toolz.yaml) | One-seed live pilot on toolz. Paid. |
| [configs/experiment.yaml](configs/experiment.yaml), [experiment-toolz.yaml](configs/experiment-toolz.yaml), [experiment-tabulate.yaml](configs/experiment-tabulate.yaml) | Campaign configs, ten seeds each. Paid. |
| [configs/repo-*.yaml](configs) | Per-target qualification configs (used by `qualify_targets.py`). |
| [configs/history-toolz.yaml](configs/history-toolz.yaml) | Historical-fix check for the Toolz `merge_with` bug. |

Campaign configs set `replay_only: false` and `require_tag: true`, so a live campaign needs the key,
`--live` and a clean tagged tree. The pilot sets `require_tag: false` and covers one seed only.
`helia experiment` caps each repository, arm and seed tuple separately, so the campaign worst case is about $378; the `api_spend_cap_usd` printed by `estimate` is the cap for one `helia run`.

## Command reference

`helia` is installed as a console script. Run it with `uv run helia ...` to use the project environment.

| Command | Purpose |
| --- | --- |
| `helia doctor` | Checks the Docker engine, Python dependencies, the presence of the API key (never printed) and free disk space. |
| `helia index CONFIG` | Prints the static repository index as JSON. |
| `helia estimate CONFIG` | Offline estimate of arm-seed runs, maximum calls, API spend cap, test jobs and a timeout-based time figure. |
| `helia run CONFIG [--run-id NAME] [--live \| --dry-run]` | Runs one experiment and prints its run directory. `--dry-run` validates and prints the configuration without running anything. |
| `helia experiment CONFIG [CONFIG ...] [--live]` | Expands configs into repository, arm and seed tuples. Prints one JSON line per tuple. Exits 1 if any tuple fails. |
| `helia report RUN_DIR` | Regenerates `report.md` and `report.html`. |
| `helia plot RUN_DIR` | Writes `learning-curves.png` (needs the `plots` extra). |
| `helia aggregate OUTPUT_DIR RUN_DIR [RUN_DIR ...]` | Pools finished runs across repositories, with paired bootstrap, two-sided p-values and Holm correction. |
| `helia bugcheck CONFIG FIX_COMMIT RUN_DIR [--output F]` | Runs the historical-fix check for every completed arm in a measured run. |
| `helia verify-fix CONFIG FIX_COMMIT GENERATED_JSON [--output F]` | Runs the same check for one generated-test file. |
| `helia sensitivity CONFIG [--exploration V ...] [--kill-weight V ...]` | Sweeps the exploration and kill-reward settings. Uses replay only. |
| `helia schemas [OUTPUT_DIR]` | Writes JSON Schemas for the contracts (default `contracts/schemas`). |

Scripts:

| Script | Purpose | Network |
| --- | --- | --- |
| `scripts/prepare_targets.py` | Clones the three pinned targets | Yes |
| `scripts/audit_targets.py` | Static licence and size audit, or a Docker audit when given configs | No, or Docker only |
| `scripts/qualify_targets.py` | Runs each original suite three times in Docker | No |
| `scripts/prepare_history.py` | Clones the Toolz checkout at the historical fix | Yes |
| `scripts/check_history.py` | Fails unless the historical-fix evidence is confirmed | No |
| `scripts/package_coverup.py` | Packages one CoverUp bundle from a metered external run | No |

## Outputs and artifacts

Each run writes a folder named by its run identifier:

```text
runs/<run-id>/
  manifest.json          identity, configuration, target and Helia provenance, image, synthetic flag
  events.jsonl           lifecycle events; no prompts, keys or exception bodies
  index.json             the repository index used
  report.md, report.html per-arm comparison, hypotheses, interpretation and limits
  learning-curves.svg    learning curves (PNG too, with the plots extra)
  metrics.csv            one row per arm and seed
  arm-summary.json       per-arm summary with confidence intervals
  hypotheses.json        verdicts for H1 to H5
  seed-N/mutants.json    sampled mutants with their feedback or held-out split
  seed-N/<arm>/
    complete.json        final metrics; its presence marks the arm complete
    generated.json       accepted generated tests
    heldout-results.json per-mutant held-out outcomes
    metrics.json         coverage, kills, timeouts, costs
    policy.json          policy state and choices
    llm-ledger.json      each reserved and actual model call
    round-N/             prompts, replies, rejections and errors per round
    triage/              bug-lead records and repro files (measured runs)
```

Aggregation writes `aggregate.json` and `aggregate.md`. Each aggregate states its scope
(repositories, seeds, synthetic or measured), its correction method and its verdicts.

Mutant and kill evidence is stored per run. Large target evidence files
(`targets/runtime-audit.json`, the historical-fix evidence) are regenerated by the scripts and
are not committed.

## Live provider and CoverUp bundles

**Anthropic provider.** The `claude-opus-5-5` model is configured with $4 and $20 per million input and output
tokens, using first-party rates recorded in the [Phase 3 record](docs/phase3-generators.md).
Helia sends no sampling parameters. The Claude API reference used in the audit says current models reject them; a live call has not confirmed this.
Requests use a 600-second client timeout because thinking shares `max_tokens`. A reply that stops at
`max_tokens` or is refused is rejected with its stop reason, not parsed.

**CoverUp.** The upstream CoverUp CLI has no monetary spend cap, so Helia does not launch CoverUp
automatically (decision A1). The `coverup` arm imports bundles that an operator produced under a
spend limit. A bundle is a JSON file with the target fingerprint, seed, model, version, cost and
call count. Helia checks each of these against the experiment, and it refuses a bundle whose cost or
calls exceed the arm budget. The check validates the record. It cannot confirm the producer's actual
API spending. Packaging uses [scripts/package_coverup.py](scripts/package_coverup.py). The manual procedure is
in the [Phase 3 record](docs/phase3-generators.md#coverup-bundles-manual-procedure).

Example bundle:

```json
{
  "schema_version": 1,
  "target_hash": "target fingerprint from the run manifest",
  "seed": 0,
  "model": "claude-opus-5-5",
  "version": "installed CoverUp version",
  "cost_usd": 0.50,
  "calls": 3,
  "tests": {
    "test_coverup_1.py": "def test_example():\n    assert True\n"
  }
}
```

## Reproducibility and resumption

- **Identity.** A run's default identifier is the first 16 hex characters of a hash over the
  configuration, the target's file contents and the implementation (`src/helia`, `contracts/`, and `uv.lock`, or the installed
  dependency versions outside a source checkout).
  Reusing a run identifier with changed inputs is refused.
- **Provenance.** The manifest records the configuration hash, the target fingerprint, the target and
  Helia Git commits and tag state, the runner image ID, and whether the run is synthetic.
- **Resume.** Rerunning the same command continues an interrupted run. Completed arms are kept. Replayed
  model responses come from the cache. Runs refuse to resume when the configuration, target contents,
  implementation or image changed.
- **Cache keys** include provider, model, prompt, generation settings and a `seed:round` sample
  identifier. They do not include the arm, so identical prompts stay paired across arms.
- **Locks.** A run folder is protected by a lock. Helia reclaims a lock only when it can verify on the
  same host that the owning process has exited. Ambiguous and foreign-host locks need manual
  investigation.
- **Tags.** Live campaign configs refuse to run unless HEAD carries a tag and both trees are clean.
- **Stability.** Each target's original suite must pass repeatedly before a run is scored, and results
  are only meaningful when the target is unchanged during the run.
- **Index limits.** Indexing refuses repositories above 10,000 Python files, 2 MB per file or 50 MB of
  source in total. Ignored directories such as `.venv` are pruned first. Python encoding declarations are
  honoured, and invalid files are recorded in `parse_errors` rather than silently dropped.
- **Replay budget.** A cached response is charged against the logical arm budget on replay, so a
  resumed run cannot exceed its caps by replaying. A reservation for a paid request that was interrupted
  stays charged, conservatively.
- **Config errors.** Malformed configuration errors are written to stderr and exit with status 1. Ctrl+C
  exits with status 130; rerun the same command to resume.

Do not change the target repository or the shared cache during a run.

## Testing, quality and CI

Local checks, in the order CI runs them:

```sh
uv run ruff check .
uv run mypy src contracts
uv run pytest -q --cov=helia --cov=contracts --cov-fail-under=75
uv run helia run configs/demo.yaml
```

Latest local run on 2026-12-07: ruff passed, mypy passed for 31 source files, coverage was 80%, and pytest gave
`77 passed, 1 skipped` (the skipped test is the Docker integration test, which needs
`HELIA_DOCKER_IMAGE`). It passed with the image set on 2026-12-06.

The test suite covers the controller and resume rules, the policy, the prompt budget, cache and
budget logic, mutant sampling and the held-out split, Docker settings, triage and historical checks,
malformed configuration handling, and the aggregation refusals.

The [CI workflow](.github/workflows/ci.yml) runs on every push and pull request:

1. Install dependencies from the lock file, then run ruff, mypy, pytest and the demo.
2. Build the runner image and run the Docker integration test.
3. Prepare and qualify the three targets in Docker.
4. Run the curated Toolz historical-fix check.
5. Upload the target runtime audit and historical evidence as artifacts.
6. Run secret scanning with gitleaks in a separate job.

The [implementation ledger](docs/implementation-status.md) records Linux CI success on the Phase 1
head (`b20c288`) and on `main` (`786a8d8`). CI for later commits was not checked from the local
environment, because the GitHub CLI is not installed there.

## Status

| Area | State | Evidence |
| --- | --- | --- |
| Foundation: configs, contracts, fakes, tests, CI | Done | 77 tests; CI workflow |
| Docker execution and sandbox | Verified locally (Windows Docker Desktop) and in Linux CI | Integration test passed 2026-12-06 |
| Target qualification (3 targets) | Verified locally on 2026-12-06 | `targets/runtime-audit.json`, all 3 targets passed |
| Historical bug check (Toolz `merge_with`) | Verified locally on 2026-12-06 | `check_history.py` confirmed |
| Guided loop, arms, policy, prompt budget | Built and tested with fakes | Phase 1 validity fixes |
| Triage and bug-lead export | Built; leads need manual confirmation | Repro files per lead; no lead confirmed by hand yet |
| Aggregation across repositories (`helia aggregate`) | Built and tested with synthetic data | Phase 4 |
| Live pilot (one seed, toolz) | **Not run** | Needs API key and spend approval |
| CoverUp bundles | **Not produced** | Manual, spend-capped procedure needed |
| Freeze tag and three-repository campaign | **Not run** | Blocked on the pilot, bundles and a tag |
| Research conclusions (H1 to H5) | **None** | No measured runs exist yet |

The full verification ledger is in [docs/implementation-status.md](docs/implementation-status.md).
The remaining work, mapped to phases and audit steps, is in its
[remaining-work table](docs/implementation-status.md#remaining-work-and-phase-mapping-2026-12-06).

## Limitations

- **No research results.** Fake-mode and synthetic output must not be used for H1 to H5. The campaign has not
  run, and results from it will be specific to three small pure-Python libraries.
- **Mutation and equivalence.** Cosmic Ray's default operators are used. Equivalent mutants are not removed,
  which lowers every arm's score and shrinks the differences between arms.
- **Held-out scope.** Held-out mutants come from the same targets and seeds as feedback mutants. Scores
  describe these repositories, not unseen code in general.
- **Statistics.** Ten seeds per target give coarse bootstrap intervals. Interval estimates across seeds
  do not establish causality.
- **Bandit signal.** With 10 rounds and up to five categories, the category bandit gets few learned choices.
  The UCB bonus is not scaled to reward size, so a null H4 may reflect too little signal.
- **Static call analysis.** Call relationships are approximate. Whole-program points-to analysis is not implemented.
- **Overlap.** A generated module is rejected when its top-level tests duplicate accepted tests with identical
  supporting context. Class-method overlap and equivalent tests with different support are not detected.
- **Real-bug evidence.** One historical bug is curated. Automatic triage records leads. Input-level
  delta debugging is not implemented, and no bug leads have been confirmed by hand.
- **Costs.** Reservations are conservative estimates of worst-case spend. Provider-side accounts are not
  limited by Helia.
- **CoverUp.** The external producer's spending cannot be enforced or independently verified by Helia.
- **Isolation.** Docker containment is not a hostile-code guarantee. Arbitrary target nondeterminism and
  very large controller memory are not hard-bounded.
- **Scale.** Fresh containers per job trade speed for isolation. Warm containers and in-job parallelism
  are not implemented.
- **Optional extensions.** Pynguin, mini-swe-agent, TestGenEval and Q-learning are not implemented.

## Repository layout

```text
.github/       CI workflow, CODEOWNERS, issue and PR templates
configs/       demo, pilot, experiment, per-target and historical configs
contracts/     versioned data models and generated JSON Schemas
docker/        runner image definition
docs/          specifications, runbooks, decisions, audit and verification records
examples/      toy (synthetic demo) and grades (live demo) example repositories
helia_dashboard/  local web dashboard and step-by-step replay of saved runs
scripts/       target preparation, audit, qualification and historical scripts
src/helia/     the package (see Architecture)
targets/       pinned target lock file, static audit, history fixture; checkouts are created locally
tests/         unit, integration and robustness tests
```

## Documentation

| Document | Contents |
| --- | --- |
| [docs/execution-guide.md](docs/execution-guide.md) | Full setup, Docker, demo walkthrough, pilot, campaign and aggregation, step by step |
| [docs/implementation-status.md](docs/implementation-status.md) | Verification ledger, limitations, remaining work mapped to phases |
| [docs/audit-2026-12-05.md](docs/audit-2026-12-05.md) | Repository audit, defects found, completion plan |
| [docs/phase3-generators.md](docs/phase3-generators.md) | Live pilot setup, budget arithmetic, CoverUp bundle procedure |
| [docs/campaign.md](docs/campaign.md) | Campaign runbook and freeze procedure |
| [docs/threats-to-validity.md](docs/threats-to-validity.md) | Internal, external, statistical and bug-lead threats |
| [docs/srs-v2.md](docs/srs-v2.md) | Software requirements: objective, invariants, hypotheses, delivery gates |
| [docs/decisions.md](docs/decisions.md) | Engineering decisions with dates |
| [docs/adr/](docs/adr) | Architecture decision records |
| [docs/validation.md](docs/validation.md) | Validation history |

## Development

```sh
uv sync --frozen --extra dev
uv run ruff check .
uv run mypy src contracts
uv run pytest -q
uv run helia schemas            # regenerate contracts/schemas after changing a contract
```

Conventions:

- Keep held-out results out of generation and policy code. The analyser must reject them.
- Any change to `src/`, `contracts/` or `uv.lock` changes the implementation hash of future runs.
  Record that in the decision log.
- Add or update tests with each behavioural change. Fake-mode tests are fine for logic; Docker behaviour
  needs the integration test.
- Do not add dependencies to the runner image unless they are hash-pinned in `requirements.lock`.

The GitHub issue and pull request templates are in [.github](.github).

## Governance and licence

- **Licence: [MIT](LICENSE).** Target repositories keep their own licences (see Target repositories).
- **Code owners.** [`.github/CODEOWNERS`](.github/CODEOWNERS) names the single maintainer. Do not require
  code-owner review until there is a second owner, because authors cannot approve their own PRs.
- **Branch protection, a project board, milestones, hosted secrets and release tags** are not configured.
  They require repository administration and are tracked in the
  [remaining-work table](docs/implementation-status.md#remaining-work-and-phase-mapping-2026-12-06).
- **Repository hygiene.** `graphify-out/cache/` is a local cache and is not tracked.

## References

- [Cosmic Ray mutation API](https://cosmic-ray.readthedocs.io/en/latest/reference/api/cosmic_ray.html)
- [Coverage dynamic contexts](https://coverage.readthedocs.io/en/latest/contexts.html)
- [CoverUp](https://github.com/plasma-umass/coverup) (external; see the upstream source for its CLI)
- [uv](https://docs.astral.sh/uv/) and [Docker Desktop](https://docs.docker.com/desktop/)
