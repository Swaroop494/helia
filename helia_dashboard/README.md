# Helia run dashboard

An offline view of one saved run. It reads artifacts, runs nothing, and needs no API key,
Docker or network.

```sh
uv run python -m helia_dashboard                      # newest run under ./runs
uv run python -m helia_dashboard runs/<run-id> --open
uv run python -m helia_dashboard runs/<run-id> --out somewhere --no-serve
uv run pytest -q tests/test_dashboard.py
```

Run from the repository root. Output goes to `runs/_dashboard/<run-id>` (already git-ignored);
the run folder is only read. The server listens on `127.0.0.1:8765`. Opening `index.html`
directly from disk does not work, because browsers block module scripts on `file://`.

## Pipeline showcase

A second page that animates a run, from saved files or while it is running.

```sh
uv run python -m helia_dashboard.showcase --open            # http://127.0.0.1:8766/
uv run python -m helia_dashboard.showcase --runs <dir> --configs <dir>
uv run python -m helia_dashboard.showcase --bundle runs/<run-id>   # refresh emergency.json
```

Load Run, then Replay or Step. Go Live starts `helia run <config>` into a new `live-*` run
folder. It never passes `--live` and drops every `*_API_KEY`, so it makes no paid calls.
The pipeline itself writes that run and its cache; the showcase only reads.

Events (`timeline.py`): `{id, kind, stage, seed, arm, round, data, source, tag}`, in the order
`run, index, mutants, [arm_started, [select, generate, validate, score, reward, policy]*,
heldout, arm_done]*, failed?, report`.

Limits: a round appears only once Helia has finished writing it; mutation diffs and uncovered
lines are not recorded; test source comes from the response cache and is omitted when the round
cannot be identified; there is no sensitivity scene; `file://` is not supported.

## Why it is outside `src/helia`

Every file under `src/helia` is part of a run's implementation hash. Keeping the dashboard
here means adding or restyling it does not change run identities or block resumption.
It is not part of the wheel.

## Tags

- **RECORDED**: read from a saved file in the run.
- **MISSING**: the file or value is absent or unreadable. Nothing is substituted.
- **PRESENTATION-ONLY**: animation timing, or the illustrative failure example.

A killed mutant is a test failing on purpose and never triggers the failure scene. The scene
plays from the run only for `original-failures.json`, an `error.json` not superseded by a
later success, or `infra_error` results.

## Third-party files

`static/vendor/` holds unmodified GSAP and Pixelify Sans builds; see `NOTICE.txt` there.
