import itertools
import json
import os
import subprocess
import sys
import threading
import urllib.error
import urllib.request
from pathlib import Path

import yaml

from contracts.models import ExecResult, Mutant
from helia.io import tree_hash
from helia_dashboard import showcase, trace
from helia_dashboard.showcase import Showcase, ordered, running, steps
from helia_dashboard.timeline import timeline


def _write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value), encoding="utf-8")


def test_timeline_order_banner_and_missing_files(tmp_path):
    _write(tmp_path / "manifest.json", {"synthetic": True, "status": "running", "config": {
        "backend": "fake", "seeds": [0], "arms": ["guided"], "reruns": 3}})
    _write(tmp_path / "seed-0/mutants.json", [{"id": "m1", "split": "feedback"}])
    arm = tmp_path / "seed-0/guided"
    _write(arm / "policy.json", {"counts": {"logic": 1}, "history": [
        {"category": "logic", "region": "r", "reward": 1.0}]})
    assert [e["kind"] for e in timeline(tmp_path)] == ["run", "mutants", "arm_started"]

    _write(arm / "metrics.json", [{"round": 1}])
    _write(arm / "round-1/results.json", [{"mutant_id": "m1", "outcome": "assert_fail",
                                           "failures": [{"phase": "call"}]}])
    events = timeline(tmp_path)
    assert [e["kind"] for e in events] == [
        "run", "mutants", "arm_started", "select", "generate", "validate", "score",
        "reward", "policy"]
    assert events[0]["data"]["banner"] == "SYNTHETIC — NOT RESEARCH EVIDENCE"
    assert events[6]["data"]["new"] == ["m1"]
    assert events[4]["data"]["code"] is None  # no ledger: never guessed
    assert len({e["id"] for e in events}) == len(events)


def test_server_refuses_foreign_requests_and_unknown_names(tmp_path):
    server = Showcase(0, tmp_path, tmp_path)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{server.server_port}/"

    def status(path, data=None, headers=None):
        request = urllib.request.Request(url + path, data=data, headers=headers or {})
        try:
            with urllib.request.urlopen(request, timeout=5) as response:
                return response.status
        except urllib.error.HTTPError as exc:
            return exc.code

    try:
        assert status("api/runs") == 200
        assert status("api/runs", headers={"Host": "evil.example"}) == 403
        assert status("api/timeline?run=..") == 404
        assert status("api/start", b"{}") == 403
        assert status("api/start", b'{"config": "../x.yaml"}', {"X-Helia": "1"}) == 400
        assert not server.live
    finally:
        server.shutdown()
        server.server_close()


def test_real_diff_failure_and_external_run(tmp_path):
    repo, run = tmp_path / "repo", tmp_path / "run"
    repo.mkdir()
    (repo / "toy.py").write_text("def f(a):\n    return a > 0\n", encoding="utf-8")
    mutant = {"id": "m1", "file": "toy.py", "line": 2, "occurrence": 0, "split": "heldout",
              "operator": "core/ReplaceComparisonOperator_Gt_GtE", "operator_args": {}}
    _write(run / "manifest.json", {"status": "running", "target_hash": tree_hash(repo), "config": {
        "repo": str(repo), "seeds": [0], "arms": ["repo"]}})
    _write(run / "seed-0/mutants.json", [mutant, {**mutant, "id": "m2", "line": 1}])
    _write(run / "seed-0/repo/heldout-results.json", [
        {"mutant_id": "m1", "outcome": "assert_fail", "failures": [
            {"phase": "call", "nodeid": "t.py::test_f", "type": "AssertionError", "message": "no"}]}])
    events = {e["kind"]: e["data"] for e in timeline(run)}
    first, second = events["mutants"]["mutants"]
    assert first["diff"] == {"before": "    return a > 0", "after": "    return a >= 0"}
    assert second["diff"] is None  # the rebuilt change is not on the recorded line
    assert events["heldout"]["breaks"]["m1"]["nodeid"] == "t.py::test_f"

    assert not running(run)  # no lock: nobody owns it
    _write(run / ".lock", {"pid": os.getpid()})
    assert running(run)


def test_fenced_reply_after_a_retry_is_shown(tmp_path):
    run, cache, key = tmp_path / "run", tmp_path / "cache", "a" * 64
    source = "def test_a():\n    assert 1\n"
    _write(run / "manifest.json", {"status": "complete", "config": {
        "seeds": [0], "arms": ["guided"], "cache": str(cache)}})
    _write(run / "seed-0/mutants.json", [])
    arm = run / "seed-0/guided"
    _write(arm / "policy.json", {"history": [{"category": "logic", "region": "r"}]})
    _write(arm / "metrics.json", [{"round": 1}])
    _write(arm / "round-1/results.json", [])
    _write(arm / "generated.json", {"t.py": source})
    _write(arm / "llm-ledger.json", [{"cache_key": key, "state": "reserved"},
                                     {"cache_key": key, "state": "complete"}])
    _write(cache / f"{key}.json", {"text": f"```python\n{source}```"})

    def shown():
        return next(e["data"]["code"] for e in timeline(run) if e["kind"] == "generate")

    assert shown() == source.strip()
    _write(cache / f"{key}.json", {"text": "```python\ndef test_other(): pass\n```"})
    assert shown() is None  # not what was accepted: never guessed


def test_trace_reports_each_mutant_as_it_finishes(tmp_path):
    path = tmp_path / "steps.jsonl"
    mutant = Mutant(id="m1", file="a.py", line=3, region="a.py::f", operator="x", occurrence=0)
    trace.now.update(file=path, seed=0, arm="guided", round=1, scoring="score", sets=itertools.count(1))
    try:
        for outcome in ("pass", "assert_fail"):
            failures = [{"phase": "call"}] if outcome != "pass" else []
            result = ExecResult(target="mutant", outcome=outcome, duration_s=0, failures=failures)
            assert trace.execute(lambda *a, r=result: r, None, "repo", {}, mutant, None) is result
        trace.execute(lambda *a: result, None, "repo", {})  # a test subset, not a mutant
    finally:
        trace.now.clear()
    *found, check = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    assert [(s["mutant"], s["killed"], s["text"]) for s in found] == [
        ("m1", False, "Mutant at a.py:3: survived."), ("m1", True, "Mutant at a.py:3: caught.")]
    assert check["check"] and check["text"] == "Test set 1 on the original code: failed."


def test_trace_explains_a_refused_test(tmp_path):
    path = tmp_path / "steps.jsonl"
    broken = ExecResult(target="original", outcome="infra_error", duration_s=0,
                        output="Traceback:\nE   ImportError: no name 'x'\n")
    trace.now.update(file=path, seed=0, arm="guided", round=3, scoring="", sandbox=2, reruns=3)
    try:
        for _ in range(2):
            trace.execute(lambda *a: broken, None, "repo", {})
    finally:
        trace.now.clear()
    told = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    texts = [step["text"] for step in told]
    assert texts[1] == "Sandbox run 3 of 3 with the new test: could not run. ImportError: no name 'x'."
    assert told[1]["sandbox"] + "." == texts[1]
    assert texts[3] == "Checking why, run 1: could not run."  # the reason is given once


def test_live_steps_and_results_never_overtake_each_other(tmp_path, monkeypatch):
    (tmp_path / "showcase-steps.jsonl").write_text("".join(
        json.dumps({"stage": "select", "seed": 0, "arm": "a", "round": n}) + "\n" for n in (1, 2)), encoding="utf-8")
    score = {"id": "score", "kind": "score", "stage": "score", "seed": 0, "arm": "a", "round": 1, "data": {}}
    readings = iter([[], [score], [score], [score]])  # the first reading just missed round 1's result
    monkeypatch.setattr(showcase, "timeline", lambda _: next(readings))
    assert [e["id"] for e in showcase.arrived(tmp_path)] == ["now/0"]
    assert [e["id"] for e in showcase.arrived(tmp_path)] == ["now/0", "score", "now/1"]


def test_joining_late_skips_only_finished_rounds():
    now = [{"id": f"now/{i}", "seed": 0, "arm": "a", "round": n} for i, n in enumerate((1, 1, 2, 2))]
    assert showcase.past(now) == {"now/0", "now/1"}
    assert showcase.past([]) == set()


def test_trace_reports_steps_of_a_real_fake_run(tmp_path):
    toy = Path(__file__).parents[1]
    config = yaml.safe_load((toy / "configs/demo.yaml").read_text(encoding="utf-8"))
    for key in ("repo", "runs", "cache"):
        config[key] = str((toy / "configs" / config[key]).resolve())
    config.update(runs=str(tmp_path), cache=str(tmp_path / "cache"), seeds=[0], arms=["guided"])
    path = tmp_path / "c.yaml"
    path.write_text(yaml.safe_dump(config), encoding="utf-8")
    subprocess.run([sys.executable, "-m", "helia_dashboard.trace", "run", str(path),
                    "--run-id", "t"], check=True, capture_output=True, timeout=90)
    found = steps(tmp_path / "t")
    assert [s["stage"] for s in found if s["round"] == 1][:3] == ["select", "generate", "generate"]
    choice = next(s["data"] for s in found if s["stage"] == "select")
    assert choice["region"] in choice["priorities"]
    merged = ordered(timeline(tmp_path / "t") + found)
    kinds = [(e["kind"], e["round"]) for e in merged]
    assert kinds.index(("now", 1)) < kinds.index(("score", 1)) < kinds.index(("now", 2))
    assert kinds[-1][0] == "report"
