import hashlib
import json
import os
import re
import subprocess
import sys
import threading
import urllib.request
from pathlib import Path

import pytest

from helia_dashboard.__main__ import STATIC, export, latest_run, main, server
from helia_dashboard.data import EXAMPLE_LABEL, SYNTHETIC_BANNER, UNKNOWN_BANNER, build

ROOT = Path(__file__).resolve().parents[1]


def put(path: Path, value) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(value if isinstance(value, str) else json.dumps(value), encoding="utf-8")


def make_run(root: Path, *, synthetic=True) -> Path:
    run = root / "run"
    final = {
        "arm": "guided", "seed": 0, "generated_tests": 2, "valid_tests": 1, "cost_usd": 0.0,
        "feedback_killed": 1, "feedback_infrastructure_errors": 0, "feedback_timeouts": 0,
        "heldout_killed": 1, "heldout_total": 2, "heldout_infrastructure_errors": 0,
        "heldout_timeouts": 0,
    }
    put(run / "manifest.json", {
        "identity": "a" * 64, "synthetic": synthetic, "status": "complete",
        "config": {"backend": "fake" if synthetic else "docker", "repo": "C:\\x\\toy"},
    })
    put(run / "index.json", {"files": ["toy.py"], "regions": [{}], "tests": {"t.py": ""}})
    put(run / "seed-0/mutants.json", [
        {"id": "a", "split": "feedback"}, {"id": "b", "split": "heldout"},
        {"id": "c", "split": "heldout"},
    ])
    arm = run / "seed-0/guided"
    put(arm / "complete.json", {"final": final, "synthetic": synthetic})
    # A killed mutant carries a test failure; it must never count as a dashboard failure.
    put(arm / "heldout-results.json", [
        {"mutant_id": "b", "outcome": "assert_fail", "failures": [{"nodeid": "t::x", "phase": "call"}]},
        {"mutant_id": "c", "outcome": "exception", "failures": [{"phase": "setup"}]},
    ])
    put(run / "report.html", "<!doctype html><body><h1>r</h1></body>")
    put(run / "report.md", "# r")
    put(run / "metrics.csv", "arm,round,feedback_killed,coverage\nguided,0,1,0.5\nguided,1,3,\n")
    put(run / "learning-curves.svg", "<svg/>")
    put(run / "arm-summary.json", {"arms": {"guided": {"heldout_score": 0.5, "seeds": 1}}})
    put(run / "hypotheses.json", {"H1": {"verdict": "inconclusive", "n": 1}})
    return run


def snapshot(root: Path) -> dict:
    return {p.relative_to(root).as_posix(): (hashlib.sha256(p.read_bytes()).hexdigest()
                                             if p.is_file() else None, p.stat().st_mtime_ns)
            for p in root.rglob("*")}


def facts(data, stage):
    return {f["label"]: f for s in data["stages"] if s["id"] == stage for f in s["facts"]}


def test_measured_run_has_recorded_values_and_no_banner(tmp_path):
    data = build(make_run(tmp_path, synthetic=False))
    assert data["synthetic"] is False and data["banner"] is None
    assert facts(data, "split")["Held-out mutants"] == {
        "label": "Held-out mutants", "value": 2, "tag": "RECORDED",
        "source": "seed-*/mutants.json", "note": "sealed until generation ends"}
    assert facts(data, "execute")["Executor"]["value"] == "Docker sandbox"
    assert data["split"][0]["mutants"][1]["killed_by"] == ["guided"]
    assert data["split"][0]["mutants"][2]["killed_by"] == []  # setup errors are not kills
    assert not data["problems"] and not data["failures"]
    assert all(s["state"] == "done" for s in data["stages"])
    # empty CSV cells are skipped, never read as zero
    assert data["curves"][1]["arms"]["guided"] == [[0, 0.5]]


def test_synthetic_banner_reaches_dashboard_and_copied_report(tmp_path):
    run = make_run(tmp_path)
    out = export(run, tmp_path / "out")
    assert json.loads((out / "data.json").read_text("utf-8"))["banner"] == SYNTHETIC_BANNER
    assert SYNTHETIC_BANNER in (out / "artifacts/report.html").read_text("utf-8")
    assert facts(build(run), "execute")["Executor"]["value"] == "FakeExecutor (no Docker ran)"
    css = (STATIC / "style.css").read_text("utf-8")
    assert ".banner { position: fixed" in css.split("@media print")[1]


def test_any_synthetic_marker_wins_and_unknown_is_flagged(tmp_path):
    run = make_run(tmp_path, synthetic=False)
    put(run / "seed-0/guided/complete.json", {"final": {}, "synthetic": True})
    assert build(run)["banner"] == SYNTHETIC_BANNER
    put(run / "seed-0/guided/complete.json", {"final": {}})
    put(run / "manifest.json", "{nope")
    assert build(run)["banner"] == UNKNOWN_BANNER


@pytest.mark.parametrize("name", ["metrics.csv", "arm-summary.json", "index.json"])
def test_missing_file_is_named_and_nothing_is_substituted(tmp_path, name):
    run = make_run(tmp_path)
    (run / name).unlink()
    data = build(run)
    assert {"file": name, "state": "missing", "detail": ""} in data["problems"]
    if name == "metrics.csv":
        assert data["curves"] == [] and data["metrics"] is None
    elif name == "arm-summary.json":
        assert data["arms"] == []
    else:
        assert facts(data, "index")["Code regions"]["tag"] == "MISSING"


@pytest.mark.parametrize("name,text", [
    ("manifest.json", "[1]"), ("arm-summary.json", "{"), ("metrics.csv", "a,b\n1\n"),
    ("seed-0/mutants.json", "{}"), ("report.md", ""),
])
def test_malformed_file_is_named(tmp_path, name, text):
    run = make_run(tmp_path)
    put(run / name, text)
    assert any(p["file"] == name and p["state"] == "malformed" for p in build(run)["problems"])


def test_no_failure_offers_only_a_tagged_example(tmp_path):
    scene = build(make_run(tmp_path))["failure"]
    assert scene["mode"] == "example" and scene["tag"] == "PRESENTATION-ONLY"
    assert scene["label"] == EXAMPLE_LABEL and scene["source"] is None


def test_recorded_failure_is_used(tmp_path):
    run = make_run(tmp_path)
    (run / "seed-0/guided/complete.json").unlink()
    put(run / "seed-0/guided/original-failures.json", [{"outcome": "assert_fail", "failures": [
        {"nodeid": "tests/t.py::test_a", "type": "AssertionError", "message": "4 != 5"}]}])
    data = build(run)
    assert data["failure"]["mode"] == "recorded" and data["failure"]["tag"] == "RECORDED"
    assert data["failure"]["source"] == "seed-0/guided/original-failures.json"
    assert data["failure"]["lines"][0] == "tests/t.py::test_a - AssertionError: 4 != 5"
    assert next(s for s in data["stages"] if s["id"] == "execute")["state"] == "failed"


def test_error_from_an_earlier_attempt_does_not_trigger(tmp_path):
    run = make_run(tmp_path)
    put(run / "seed-0/guided/error.json", {"error": "docker gone"})
    data = build(run)
    assert data["failures"][0]["superseded"] and data["failure"]["mode"] == "example"


def test_export_never_writes_into_the_run(tmp_path):
    run = make_run(tmp_path)
    before = snapshot(run)
    export(run, tmp_path / "out")
    export(run, tmp_path / "out")
    assert snapshot(run) == before
    for bad in [run, run / "dash", tmp_path]:
        with pytest.raises(ValueError, match="outside"):
            export(run, bad)


def test_stale_artifact_copies_are_removed(tmp_path):
    run = make_run(tmp_path)
    out = export(run, tmp_path / "out")
    (run / "report.md").unlink()
    export(run, out)
    assert not (out / "artifacts/report.md").exists()


def test_timing_table_is_fixed_and_motion_is_deterministic():
    timing = json.loads((STATIC / "timing.json").read_text("utf-8"))
    intro = timing["intro"]
    # words in the headline (11) and six nodes: the intro must stay under two seconds
    assert intro["word"] + 10 * intro["wordStagger"] < 2
    assert intro["nodesAt"] + intro["node"] + 5 * intro["nodeStagger"] < 2
    assert timing["ui"]["panel"] < 0.3 and timing["ui"]["exit"] < 0.3
    for script in STATIC.glob("*.js"):
        assert not re.search(r"Math\.random|Date\.now|new Date|random\(", script.read_text("utf-8"))


def test_no_external_urls_in_our_front_end():
    for path in [*STATIC.glob("*.js"), *STATIC.glob("*.css"), *STATIC.glob("*.html")]:
        urls = re.findall(r"https?://[^\s\"')]+", path.read_text("utf-8"))
        assert all(u.startswith("http://www.w3.org/") for u in urls), (path.name, urls)


def test_entry_point_builds_and_serves(tmp_path, capsys):
    run = make_run(tmp_path)
    main([str(run), "--out", str(tmp_path / "out"), "--no-serve"])
    assert "Wrote" in capsys.readouterr().out
    with server(tmp_path / "out", 0) as httpd:
        thread = threading.Thread(target=httpd.serve_forever, daemon=True)
        thread.start()
        url = f"http://127.0.0.1:{httpd.server_port}/app.js"
        with urllib.request.urlopen(url) as response:
            assert response.headers["Content-Type"] == "text/javascript"
            assert "default-src 'self'" in response.headers["Content-Security-Policy"]
        httpd.shutdown()
    with pytest.raises(SystemExit):
        main([str(tmp_path / "nowhere"), "--no-serve"])


def test_default_run_prefers_finished_real_results(tmp_path):
    for i, (name, value) in enumerate([
            ("real", {"status": "complete", "synthetic": False}),
            ("failed", {"status": "partial", "synthetic": False}),
            ("fake", {"status": "complete", "synthetic": True})]):
        put(tmp_path / name / "manifest.json", value)
        os.utime(tmp_path / name / "manifest.json", (i, i))
    assert latest_run(tmp_path).name == "real"
    put(tmp_path / "real/manifest.json", "{nope")
    os.utime(tmp_path / "real/manifest.json", (0, 0))
    assert latest_run(tmp_path).name == "fake"


def test_never_imports_experiment_or_backend_code():
    code = ("import sys, helia_dashboard.__main__\n"
            "bad = [m for m in sys.modules if m.split('.')[0] in "
            "{'helia', 'contracts', 'anthropic', 'cosmic_ray'}]\n"
            "assert not bad, bad")
    subprocess.run([sys.executable, "-c", code], cwd=ROOT, check=True)


def test_partial_totals_are_missing_not_recorded(tmp_path):
    run = make_run(tmp_path)
    put(run / "seed-0/repo/heldout-results.json", [])
    data = build(run)
    assert facts(data, "heldout")["Held-out kills (all arms)"]["tag"] == "MISSING"
    assert facts(data, "generate")["Tests generated"]["value"] is None
