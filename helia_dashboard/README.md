# Helia run dashboard

An offline view of one saved run. It reads artifacts, runs nothing, and needs no API key,
Docker or network.

```sh
uv run python -m helia_dashboard                      # newest finished real run under ./runs
uv run python -m helia_dashboard runs/<run-id> --open
uv run python -m helia_dashboard runs/<run-id> --out somewhere --no-serve
uv run pytest -q tests/test_dashboard.py
```

Run from the repository root. Output goes to `runs/_dashboard/<run-id>` (already git-ignored);
the run folder is only read. The server listens on `127.0.0.1:8765`. Opening `index.html`
directly from disk does not work, because browsers block module scripts on `file://`.

## Pipeline showcase

`python -m helia_dashboard` (port 8765) links to it as **▶ Agent view**. To see each step as it
happens, start the run through the tracing wrapper, which takes the same arguments as `helia`:

```sh
uv run python -m helia_dashboard.trace run <config> --live
```

**Go Live** does this itself and opens straight into Agent view. A plain `helia run` can only be
followed round by round. The data is real; the cursor, zoom and typing are drawn by the page, which
controls nothing. For a presentation, follow [DEMO.md](DEMO.md).

A second page that animates a run, from saved files or while it is running.

```sh
uv run python -m helia_dashboard.showcase --open            # http://127.0.0.1:8766/
uv run python -m helia_dashboard.showcase --runs <dir> --configs <dir>
uv run python -m helia_dashboard.showcase --bundle runs/<run-id>   # refresh emergency.json
```

**Agent view** hands the window to a scripted cursor that loads the selected run and plays all of
it, zooming into each step (Esc exits). Otherwise: Load Run, then Replay or Step. To watch a real
run, start it in a terminal as above. Agent view switches to a run by itself when it starts; for one
that is already running, reload the page and press Agent view or Watch. The page only reads. Go Live starts `helia run <config>` into a new `live-*` run
folder. It never passes `--live` and drops every `*_API_KEY`, so it makes no paid calls.
The pipeline itself writes that run and its cache; the showcase only reads.

Events (`timeline.py`): `{id, kind, stage, seed, arm, round, data, source, tag}`, in the order
`run, index, mutants, [arm_started, [select, generate, validate, score, reward, policy]*,
heldout, arm_done]*, failed?, report`.

Limits: without the tracing wrapper a round appears only once Helia has finished writing it; a mutated line is rebuilt with
Cosmic Ray only while the target code matches the run's hash; uncovered lines are not shown; test source comes from the response cache and is omitted when the round
cannot be identified; there is no sensitivity scene; `file://` is not supported.

## Why it is outside `src/helia`

Every file under `src/helia` is part of a run's implementation hash. Keeping the dashboard
here means adding or restyling it does not change run identities or block resumption.
It is not part of the wheel.

## Tags

- **RECORDED**: read from a saved file in the run.
- **MISSING**: the file or value is absent or unreadable. Nothing is substituted.
- **PRESENTATION-ONLY**: animation timing, or the illustrative failure example.

In the showcase, the mutated line is the one exception: it is rebuilt from the recorded mutant with
Cosmic Ray, not read from a saved file.

A killed mutant is a test failing on purpose and never triggers the failure scene. The scene
plays from the run only for `original-failures.json`, an `error.json` not superseded by a
later success, or `infra_error` results.

## Third-party files

`static/vendor/` holds unmodified GSAP and Pixelify Sans builds; see `NOTICE.txt` there.
