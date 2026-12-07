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
