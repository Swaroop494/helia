import json
import os
import subprocess
import sys
import threading
import urllib.error
import urllib.request
from pathlib import Path

import yaml

from helia.io import tree_hash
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
    merged = ordered(timeline(tmp_path / "t") + found)
    kinds = [(e["kind"], e["round"]) for e in merged]
    assert kinds.index(("now", 1)) < kinds.index(("score", 1)) < kinds.index(("now", 2))
    assert kinds[-1][0] == "report"
