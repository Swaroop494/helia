import json
import threading
import urllib.error
import urllib.request

from helia_dashboard.showcase import Showcase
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
