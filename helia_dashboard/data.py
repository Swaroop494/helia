"""Turn one run directory's artifacts into dashboard JSON. Reads only.

Every fact is RECORDED (value read from a named file) or MISSING (value is None).
Nothing is estimated or substituted.
"""

import csv
import json
import statistics
from pathlib import Path
from typing import Any

RECORDED, MISSING, PRESENTATION = "RECORDED", "MISSING", "PRESENTATION-ONLY"
SYNTHETIC_BANNER = "SYNTHETIC — NOT RESEARCH EVIDENCE"
UNKNOWN_BANNER = "PROVENANCE UNKNOWN — NOT RESEARCH EVIDENCE"
EXAMPLE_LABEL = "PRESENTATION-ONLY — illustrative failure, not from this run."

# name -> parser kind. These are the only files ever copied out of a run.
ARTIFACTS = {
    "report.html": "text",
    "report.md": "text",
    "metrics.csv": "csv",
    "learning-curves.svg": "text",
    "arm-summary.json": "json",
    "hypotheses.json": "json",
    "manifest.json": "json",
}
# shortcut: files above this are reported malformed rather than loaded, raise if real runs need it.
MAX_BYTES = 20_000_000


class Reader:
    """Reads run files once and remembers which ones are missing or unreadable."""

    def __init__(self, root: Path):
        self.root = root
        self.problems: dict[str, dict] = {}

    def name(self, path: Path) -> str:
        return path.relative_to(self.root).as_posix()

    def problem(self, name: str, state: str, detail: str = "") -> None:
        self.problems[name] = {"file": name, "state": state, "detail": detail}

    def read(self, name: str, kind: str = "json", *, required: bool = True):
        path = self.root / name
        # A link could point anywhere on disk; the dashboard only shows the run's own files.
        if not path.is_file() or not path.resolve().is_relative_to(self.root.resolve()):
            if required:
                self.problem(name, "missing")
            return None
        try:
            if path.stat().st_size > MAX_BYTES:
                raise ValueError(f"larger than {MAX_BYTES} bytes")
            text = path.read_text(encoding="utf-8")
            if kind == "json":
                return json.loads(text)
            if kind == "csv":
                rows = list(csv.DictReader(text.splitlines(), strict=True))
                if not rows or any(None in r or None in r.values() for r in rows):
                    raise ValueError("empty or ragged CSV")
                return rows
            if not text.strip():
                raise ValueError("empty file")
            return text
        except (OSError, ValueError, csv.Error, RecursionError) as exc:
            self.problem(name, "malformed", str(exc)[:200])
            return None

    def expect(self, name: str, kind: type, *, required: bool = True):
        """JSON file that must hold the given top-level type."""
        value = self.read(name, required=required)
        if value is not None and not isinstance(value, kind):
            self.problem(name, "malformed", f"expected a JSON {kind.__name__}")
            return None
        return value


def fact(label: str, value, source: str, note: str = "") -> dict:
    return {
        "label": label,
        "value": value,
        "tag": MISSING if value is None else RECORDED,
        "source": source,
        "note": note,
    }


def _number(text):
    try:
        return float(text)
    except (TypeError, ValueError):
        return None


def _result_lines(result: dict) -> list[str]:
    lines = []
    for f in result.get("failures") or []:
        if isinstance(f, dict):
            lines.append(f"{f.get('nodeid')} - {f.get('type')}: {f.get('message')}")
    output = str(result.get("output") or "").strip()
    lines += output.splitlines()[-6:]
    return lines or [f"outcome: {result.get('outcome')} (no further output recorded)"]


def _failure(stage, title, source, lines, superseded=False, arm=None, seed=None) -> dict:
    return {
        "stage": stage,
        "title": title,
        "source": source,
        "lines": [str(line)[:400] for line in lines][:12],
        "superseded": superseded,
        "arm": arm,
        "seed": seed,
        "tag": RECORDED,
    }


def _failures(reader: Reader, arm_dirs: list[Path], manifest: dict) -> list[dict]:
    """Real failures only. A mutant that fails a test is a kill, not a failure."""
    found = []
    complete_run = manifest.get("status") == "complete"
    run_error = reader.expect("error.json", dict, required=False)
    if run_error:
        found.append(_failure(
            "execute", "Run stopped with an error", "error.json",
            [f"{run_error.get('type')}: {run_error.get('message')}"], superseded=complete_run))
    for directory in arm_dirs:
        arm, seed = directory.name, directory.parent.name.removeprefix("seed-")
        base = reader.name(directory)
        done = (directory / "complete.json").is_file()
        where = {"arm": arm, "seed": seed}
        originals = reader.expect(f"{base}/original-failures.json", list, required=False)
        bad = [r for r in originals or [] if isinstance(r, dict) and r.get("outcome") != "pass"]
        if bad:
            found.append(_failure(
                "execute", "Original test suite failed", f"{base}/original-failures.json",
                _result_lines(bad[0]), superseded=done, **where))
        error = reader.expect(f"{base}/error.json", dict, required=False)
        if error:
            found.append(_failure(
                "execute", "Arm failed", f"{base}/error.json", [error.get("error")],
                superseded=done, **where))
        for path in sorted(directory.glob("round-*/error.json")):
            name = reader.name(path)
            value = reader.expect(name, dict)
            if value:
                found.append(_failure(
                    "execute", "Generation round failed", name,
                    [f"{value.get('type')}: {value.get('reason')}"], superseded=done, **where))
        results = [reader.name(p) for p in sorted(directory.glob("round-*/results.json"))]
        for name in [*results, f"{base}/heldout-results.json"]:
            rows = reader.expect(name, list, required=False)
            infra = [r for r in rows or []
                     if isinstance(r, dict) and r.get("outcome") == "infra_error"]
            if infra:
                stage = "heldout" if name.endswith("heldout-results.json") else "execute"
                found.append(_failure(
                    stage, f"{len(infra)} infrastructure error(s)", name,
                    _result_lines(infra[0]), **where))
    return found


def killed(r) -> bool:
    # Mirrors helia.analysis.killed without importing experiment code.
    return (isinstance(r, dict) and r.get("outcome") in {"assert_fail", "exception"}
            and any(isinstance(f, dict) and f.get("phase") == "call"
                    for f in r.get("failures") or []))


def _curves(rows) -> list[dict]:
    """Seed means per arm and round, matching learning-curves.svg."""
    series = []
    for key, label in [("feedback_killed", "Feedback mutants killed"), ("coverage", "Coverage")]:
        values: dict[str, dict[int, list[float]]] = {}
        for row in rows or []:
            number, round_ = _number(row.get(key)), _number(row.get("round"))
            if number is not None and round_ is not None and row.get("arm"):
                values.setdefault(row["arm"], {}).setdefault(int(round_), []).append(number)
        if values:
            series.append({"key": key, "label": label, "arms": {
                arm: [[n, statistics.mean(v)] for n, v in sorted(by_round.items())]
                for arm, by_round in sorted(values.items())}})
    return series


def _split(reader: Reader, seeds: list[Path]) -> list[dict]:
    """Per seed: the sampled mutants and which arms killed each one."""
    out = []
    for seed_dir in seeds:
        name = f"{seed_dir.name}/mutants.json"
        mutants = reader.expect(name, list)
        if mutants is None:
            continue
        kills: dict[str, list[str]] = {}
        scored = []
        for arm_dir in sorted(p for p in seed_dir.iterdir() if p.is_dir()):
            held = reader.expect(f"{reader.name(arm_dir)}/heldout-results.json", list)
            if held is None:
                continue
            scored.append(arm_dir.name)
            for r in held:
                if killed(r):
                    kills.setdefault(str(r.get("mutant_id")), []).append(arm_dir.name)
        out.append({
            "seed": seed_dir.name.removeprefix("seed-"),
            "source": name,
            "scored_arms": scored,
            "mutants": [
                {"id": str(m.get("id")), "split": m.get("split"), "file": m.get("file"),
                 "line": m.get("line"), "operator": m.get("operator"),
                 "killed_by": kills.get(str(m.get("id")), [])}
                for m in mutants if isinstance(m, dict)
            ],
        })
    return out


def build(run_dir: Path) -> dict:
    run_dir = Path(run_dir).resolve()
    if not run_dir.is_dir():
        raise ValueError(f"Not a run directory: {run_dir}")
    reader = Reader(run_dir)
    loaded: dict[str, Any] = {name: reader.read(name, kind) for name, kind in ARTIFACTS.items()}
    for name in ["manifest.json", "arm-summary.json", "hypotheses.json"]:
        if loaded[name] is not None and not isinstance(loaded[name], dict):
            reader.problem(name, "malformed", "expected a JSON dict")
            loaded[name] = None
    manifest = loaded["manifest.json"] or {}
    config: dict[str, Any] = manifest.get("config") or {}
    if not isinstance(config, dict):
        config = {}
    index = reader.expect("index.json", dict)
    seeds = sorted((p for p in run_dir.glob("seed-*") if p.is_dir()),
                   key=lambda p: (len(p.name), p.name))
    arm_dirs = [a for s in seeds for a in sorted(s.iterdir()) if a.is_dir()]
    split = _split(reader, seeds)
    finals, flags = [], [manifest.get("synthetic")]
    for directory in arm_dirs:
        done = reader.expect(f"{reader.name(directory)}/complete.json", dict)
        if done:
            flags.append(done.get("synthetic"))
            if isinstance(done.get("final"), dict):
                finals.append(done["final"])
    # Any synthetic marker wins; only an explicit false manifest counts as measured.
    if any(flag is True for flag in flags) or config.get("backend") == "fake":
        synthetic, banner = True, SYNTHETIC_BANNER
    elif manifest.get("synthetic") is False:
        synthetic, banner = False, None
    else:
        synthetic, banner = None, UNKNOWN_BANNER

    mutants = [m for s in split for m in s["mutants"]]
    rounds = [p for a in arm_dirs for p in a.glob("round-*") if p.is_dir()]
    rejected = [reader.name(p / "rejected.json") for p in rounds if (p / "rejected.json").is_file()]
    backend = config.get("backend")

    def total(key):
        values = [f.get(key) for f in finals]
        # A sum over only some arm runs is not the run's total.
        if not values or len(finals) != len(arm_dirs) or any(not isinstance(v, int | float) for v in values):
            return None
        return sum(values)

    def count(items, source_ok):
        return len(items) if source_ok else None

    summary = (loaded["arm-summary.json"] or {}).get("arms")
    arms = [{"arm": name, **values} for name, values in summary.items()
            if isinstance(values, dict)] if isinstance(summary, dict) else []
    per_arm = "seed-*/*/complete.json"
    present = [n for n, v in loaded.items() if v is not None]
    executor = ("FakeExecutor (no Docker ran)" if backend == "fake"
                else "Docker sandbox" if backend == "docker" else None)

    stages = [
        ("index", "Index", "Read the target's source without importing it.", index is not None, [
            fact("Source files", len(index.get("files", [])) if index else None, "index.json"),
            fact("Code regions", len(index.get("regions", [])) if index else None, "index.json"),
            fact("Existing test files", len(index.get("tests", {})) if index else None,
                 "index.json"),
        ]),
        ("split", "Sample and seal", "Make mutants (deliberate small bugs), then lock some away.",
         bool(split), [
             fact("Seeds", count(split, split), "seed-*/mutants.json"),
             fact("Feedback mutants",
                  count([m for m in mutants if m["split"] == "feedback"], split),
                  "seed-*/mutants.json", "visible to the generator"),
             fact("Held-out mutants",
                  count([m for m in mutants if m["split"] == "heldout"], split),
                  "seed-*/mutants.json", "sealed until generation ends"),
         ]),
        ("generate", "Generate tests", "Ask for pytest tests, guided by feedback failures.",
         bool(finals), [
             fact("Tests generated", total("generated_tests"), per_arm),
             fact("Tests accepted", total("valid_tests"), per_arm),
             fact("Rounds rejected", count(rejected, arm_dirs), "round-*/rejected.json"),
             fact("Model", config.get("model") or None, "manifest.json"),
             fact("API cost (USD)", total("cost_usd"), per_arm),
         ]),
        ("execute", "Run tests", "Run accepted tests against the feedback mutants.",
         bool(finals), [
             fact("Executor", executor, "manifest.json"),
             fact("Feedback kills (all arms)", total("feedback_killed"), per_arm, "summed over arms and seeds"),
             fact("Infrastructure errors", total("feedback_infrastructure_errors"), per_arm),
             fact("Timeouts", total("feedback_timeouts"), per_arm, "never counted as kills"),
         ]),
        ("heldout", "Score held-out", "Open the sealed mutants once and score every arm.",
         bool(finals), [
             fact("Held-out kills (all arms)", total("heldout_killed"), per_arm, "summed over arms and seeds"),
             fact("Held-out trials", total("heldout_total"), per_arm),
             fact("Infrastructure errors", total("heldout_infrastructure_errors"), per_arm),
             fact("Timeouts", total("heldout_timeouts"), per_arm),
         ]),
        ("report", "Report", "Write metrics, curves, verdicts and evidence.",
         len(present) == len(ARTIFACTS), [
             fact("Run status", manifest.get("status"), "manifest.json"),
             fact("Artifacts readable", len(present), "run directory", f"of {len(ARTIFACTS)}"),
         ]),
    ]
    failures = _failures(reader, arm_dirs, manifest)
    failed = {f["stage"] for f in failures if not f["superseded"]}
    live = [f for f in failures if not f["superseded"]]
    if live:
        scene = {"mode": "recorded", "tag": RECORDED, **live[0]}
    else:
        # Illustrative text only. Names are generic so it cannot pass for this run's output.
        scene = {"mode": "example", "tag": PRESENTATION, "label": EXAMPLE_LABEL,
                 "title": "Example: original test suite failed", "source": None, "lines": [
                     "tests/test_example.py::test_upper_bound - AssertionError: assert 11 == 10",
                     "outcome: assert_fail (illustration)",
                 ]}

    hypotheses = loaded["hypotheses.json"] or {}
    return {
        "run": {"name": run_dir.name,
                "facts": [
                    fact("Run", manifest.get("identity", "")[:16] or None, "manifest.json"),
                    fact("Target", Path(str(config["repo"]).replace("\\", "/")).name
                         if config.get("repo") else None, "manifest.json"),
                    fact("Backend", backend, "manifest.json"),
                    fact("Status", manifest.get("status"), "manifest.json"),
                    fact("Time in arms (s)", total("duration_s"), per_arm),
                ]},
        "synthetic": synthetic,
        "banner": banner,
        "stages": [
            {"id": key, "title": title, "blurb": blurb, "facts": facts,
             "state": "failed" if key in failed else "done" if ok else "missing"}
            for key, title, blurb, ok, facts in stages
        ],
        "split": split,
        "arms": arms,
        "curves": _curves(loaded["metrics.csv"]),
        "metrics": loaded["metrics.csv"],
        "hypotheses": [{"name": k, "verdict": v.get("verdict"), "n": v.get("n")}
                       for k, v in hypotheses.items() if isinstance(v, dict)],
        "rejected": rejected,
        "artifacts": [
            {"name": name,
             "state": reader.problems.get(name, {}).get("state", "ok"),
             "detail": reader.problems.get(name, {}).get("detail", "")}
            for name in ARTIFACTS
        ],
        "problems": sorted(reader.problems.values(), key=lambda p: p["file"]),
        "failures": failures,
        "failure": scene,
    }
