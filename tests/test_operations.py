import pytest

from helia.fakes import FakeLLM
from helia.llm import AnthropicProvider, BudgetExceeded, CachedLLM


def test_bugcheck_evaluates_each_arm_and_preserves_missing(tmp_path, monkeypatch):
    import json

    from helia.analysis.bugcheck import bugcheck
    from helia.controller.config import Config
    from helia.io import tree_hash, write_json

    repo = tmp_path / "repo"
    repo.mkdir()
    run = tmp_path / "run"
    config = Config(repo=repo, backend="fake", arms=["repo", "guided"], seeds=[0])
    write_json(run / "manifest.json", {"synthetic": False, "target_hash": tree_hash(repo)})
    write_json(run / "seed-0/repo/complete.json", {})
    monkeypatch.setattr("helia.analysis.bugcheck.verify_fix", lambda *a: {"confirmed": True})
    output = bugcheck(config, "commit", run, object(), tmp_path / "evidence.json")
    records = json.loads(output.read_text())["arms"]
    assert records[0]["result"]["confirmed"]
    assert "error" in records[1]


def test_bootstrap_and_undefined_metrics():
    from helia.controller.metrics import bootstrap, summarize

    assert bootstrap([0.25]) is None
    assert bootstrap([0.25, 0.25]) == [0.25, 0.25]
    assert bootstrap([0, 0.5, 1]) == bootstrap([0, 0.5, 1])
    row = {"arm": "repo", "heldout_killed": 0, "heldout_total": 10,
           "generated_tests": 0, "valid_tests": 0, "cost_usd": 0}
    metric = summarize([row])["arms"]["repo"]
    assert metric["heldout_score"] == 0
    assert metric["heldout_score_ci95"] is None
    assert metric["cost_per_killed_mutant"] is None and metric["valid_test_rate"] is None


def test_estimate_caps_cost_and_counts_arm_seeds(tmp_path):
    from helia.controller.config import Config
    from helia.controller.estimate import estimate

    config = Config(repo=tmp_path, backend="fake", arms=["repo", "guided"], seeds=[1, 2])
    result = estimate(config)
    assert result["arm_seed_runs"] == 4 and result["max_generation_calls"] == 20
    assert result["api_spend_cap_usd"] == 0
    config.backend = "docker"
    config.replay_only = False
    config.run_budget_usd = 2
    assert estimate(config)["api_spend_cap_usd"] == 2


def test_doctor_is_bounded_and_does_not_expose_key(monkeypatch):
    import json
    import subprocess

    from helia.diagnostics import doctor

    monkeypatch.setenv("ANTHROPIC_API_KEY", "secret-sentinel")
    monkeypatch.setattr("helia.diagnostics.shutil.which", lambda _: "docker")

    def timeout(*args, **kwargs):
        assert kwargs["timeout"] == 10
        raise subprocess.TimeoutExpired("docker", 10)

    monkeypatch.setattr("helia.diagnostics.subprocess.run", timeout)
    result = doctor()
    assert not result["ready"] and result["api_key_set"]
    assert "secret-sentinel" not in json.dumps(result)


@pytest.mark.parametrize("updates", [{"timeout_s": float("inf")}, {"budget_usd": float("nan")},
                                    {"seeds": [-1]}, {"source_dirs": []}, {"reruns": 100},
                                    {"max_tokens": 100000}])
def test_config_rejects_unbounded_or_invalid_values(tmp_path, updates):
    from pydantic import ValidationError

    from helia.controller.config import Config

    with pytest.raises(ValidationError):
        Config(repo=tmp_path, backend="fake", **updates)


def test_retries_reserve_each_attempt(tmp_path, monkeypatch):
    from helia.llm import TransientProviderError

    waits = []
    monkeypatch.setattr("helia.llm.time.sleep", waits.append)

    class Failing(FakeLLM):
        def complete(self, *args):
            raise TransientProviderError("ambiguous")

    llm = CachedLLM(Failing(), tmp_path / "cache", tmp_path / "ledger.json",
                    "fake", 1, 5, 1, 1)
    with pytest.raises(TransientProviderError):
        llm.complete("prompt")
    assert waits == [0.25, 0.5]
    assert len(llm.spend) == 3
    assert llm.cost > 0


def test_docker_transient_retry(monkeypatch):
    from helia.executor import DockerExecutor

    executor = DockerExecutor.__new__(DockerExecutor)
    calls = []

    def job(*args):
        calls.append(1)
        if len(calls) < 3:
            raise RuntimeError("docker unavailable")
        return {"ok": True}

    monkeypatch.setattr(executor, "_job_once", job)
    monkeypatch.setattr("helia.executor.time.sleep", lambda _: None)
    assert executor._job(None, {}, "result.json") == {"ok": True}


def test_lock_only_reclaims_verified_local_dead_owner(tmp_path, monkeypatch):
    import json
    import os
    import socket

    from helia.locking import acquire_lock, process_dead

    assert not process_dead(os.getpid())
    path = tmp_path / ".lock"
    for owner in ["123", {"pid": 123, "host": "other-host"},
                  {"pid": 123, "host": socket.gethostname()}]:
        path.write_text(json.dumps(owner))
        monkeypatch.setattr("helia.locking.process_dead", lambda _: False)
        with pytest.raises(RuntimeError, match="not verified dead"):
            acquire_lock(path)
    monkeypatch.setattr("helia.locking.process_dead", lambda _: True)
    acquire_lock(path)
    assert json.loads(path.read_text())["pid"] == os.getpid()


def test_audit_reruns_and_preserves_licence(tmp_path):
    from contracts.models import ExecResult
    from helia.audit import audit_target
    from helia.controller.config import Config

    (tmp_path / "toy.py").write_text("def f(): return 1\n")
    (tmp_path / "LICENSE").write_text("licence evidence")

    class Executor:
        calls = 0

        def run(self, *_):
            self.calls += 1
            return ExecResult(target="original", duration_s=0.1,
                              outcome="pass" if self.calls < 4 else "assert_fail")

    executor = Executor()
    result = audit_target(Config(repo=tmp_path, source_dirs=["toy.py"], backend="fake"), executor)
    assert executor.calls == 4
    assert result["flaky"] and not result["qualified"]
    assert result["licence_texts"]["LICENSE"] == "licence evidence"


def test_matrix_is_cartesian_and_resumable(tmp_path, monkeypatch):
    from pathlib import Path

    from helia.controller.config import load_config
    from helia.controller.matrix import run_matrix

    config = load_config(Path(__file__).resolve().parents[1] / "configs/demo.yaml")
    config.runs = tmp_path / "runs"
    config.cache = tmp_path / "cache"
    config.arms = ["repo", "guided"]
    config.seeds = [0, 1]
    monkeypatch.setattr("helia.controller.matrix.load_config", lambda _: config)
    first = list(run_matrix([tmp_path / "fake.yaml"]))
    assert len(first) == 4
    assert len({r["run_dir"] for r in first}) == 4
    complete = list(config.runs.glob("*/seed-*/*/complete.json"))
    timestamps = [p.stat().st_mtime_ns for p in complete]
    assert list(run_matrix([tmp_path / "fake.yaml"])) == first
    assert [p.stat().st_mtime_ns for p in complete] == timestamps
    for entry in first:
        directory = Path(entry["run_dir"])
        assert "<table>" in (directory / "report.html").read_text()
        assert "SYNTHETIC" in (directory / "report.html").read_text()
        assert "| Arm |" in (directory / "report.md").read_text()
        import xml.etree.ElementTree as ET

        ET.parse(directory / "learning-curves.svg")


def test_paid_provider_requires_explicit_opt_in(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "not-a-real-key")
    with pytest.raises(RuntimeError, match="--live"):
        AnthropicProvider().complete("model", "prompt", {})
    monkeypatch.delenv("ANTHROPIC_API_KEY")
    with pytest.raises(RuntimeError, match="ANTHROPIC_API_KEY"):
        AnthropicProvider(live=True).complete("model", "prompt", {})


def test_shared_run_cap_survives_new_arm(tmp_path):
    shared = tmp_path / "run-spend.json"
    first = CachedLLM(FakeLLM(), tmp_path / "cache", tmp_path / "a/ledger.json",
                      "fake", 10, 10, 1, 1, run_spend_path=shared, run_budget_usd=0.004)
    first.complete("one")
    second = CachedLLM(FakeLLM(), tmp_path / "cache", tmp_path / "b/ledger.json",
                       "fake", 10, 10, 1, 1, run_spend_path=shared, run_budget_usd=0)
    with pytest.raises(BudgetExceeded, match="Run-wide"):
        second.complete("two")
    assert second.complete("one").cached


def test_live_request_sends_no_sampling_parameters(monkeypatch):
    import anthropic

    sent = {}

    class Client:
        def __init__(self, **_):
            self.messages = self

        def create(self, **kwargs):
            sent.update(kwargs)
            usage = type("Usage", (), {"input_tokens": 1, "output_tokens": 1})
            return type("Response", (), {"content": [], "usage": usage, "stop_reason": "end_turn"})

    monkeypatch.setenv("ANTHROPIC_API_KEY", "not-a-real-key")
    monkeypatch.setattr(anthropic, "Anthropic", Client)
    AnthropicProvider(live=True).complete("model", "prompt", {"max_tokens": 128})
    assert set(sent) == {"model", "messages", "max_tokens"}


def test_openai_compatible_provider(monkeypatch):
    import io
    import json
    import urllib.error

    from helia.llm import OpenAICompatProvider

    monkeypatch.delenv("NVIDIA_API_KEY", raising=False)
    monkeypatch.delenv("HELIA_BASE_URL", raising=False)
    with pytest.raises(RuntimeError, match="NVIDIA_API_KEY"):
        OpenAICompatProvider(live=True).complete("model", "prompt", {})
    monkeypatch.setenv("NVIDIA_API_KEY", "not-a-real-key")
    with pytest.raises(RuntimeError, match="--live"):
        OpenAICompatProvider().complete("model", "prompt", {})

    sent, waits = [], []
    body = {"choices": [{"message": {"content": None}, "finish_reason": "length"}],
            "usage": {"prompt_tokens": 3, "completion_tokens": 4}}

    def urlopen(request, timeout):
        sent.append(request)
        if len(sent) == 1:
            raise urllib.error.HTTPError(request.full_url, 429, "slow down",
                                         {"Retry-After": "7"}, io.BytesIO(b""))
        return io.BytesIO(json.dumps(body).encode())

    monkeypatch.setattr("helia.llm.urllib.request.urlopen", urlopen)
    monkeypatch.setattr("helia.llm.time.sleep", waits.append)
    reply = OpenAICompatProvider(live=True).complete("model", "prompt", {"max_tokens": 128})
    assert waits == [7]
    assert sent[1].full_url == "https://integrate.api.nvidia.com/v1/chat/completions"
    assert set(json.loads(sent[1].data)) == {"model", "messages", "max_tokens"}
    assert (reply.text, reply.stop_reason, reply.output_tokens) == ("", "max_tokens", 4)


def test_coverup_bundle_round_trips_through_importer(tmp_path):
    from helia.baselines import build_coverup_bundle, load_coverup
    from helia.io import tree_hash, write_json

    repo, tests = tmp_path / "repo", tmp_path / "generated"
    repo.mkdir()
    tests.mkdir()
    (repo / "m.py").write_text("x = 1\n")
    (tests / "test_m.py").write_text("def test_x():\n    assert True\n")
    bundle = build_coverup_bundle(repo, tests, 3, "claude-opus-5-5", "0.0", 0.5, 4)
    write_json(tmp_path / "bundle/seed-3.json", bundle)
    loaded = load_coverup(tmp_path / "bundle", tree_hash(repo), 3, "claude-opus-5-5", 1, 10)
    assert loaded.tests == {"test_m.py": "def test_x():\n    assert True\n"}
    with pytest.raises(ValueError, match="budget"):
        load_coverup(tmp_path / "bundle", tree_hash(repo), 3, "claude-opus-5-5", 0.1, 10)


def _fake_run(root, repo, arm, seed, killed, policy=None, synthetic=False):
    from helia.io import write_json

    run = root / f"{repo}-{arm}-{seed}"
    write_json(run / "manifest.json", {"synthetic": synthetic, "target_hash": repo,
                                       "config": {"repo": f"x/{repo}", "rounds": 2}})
    folder = run / f"seed-{seed}" / arm
    final = {"arm": arm, "seed": seed, "heldout_killed": killed, "heldout_total": 10,
             "coverage": 0.5, "unique_failures": killed, "cost_usd": 1.0, "round": 3}
    rounds = [{"round": n, "unique_failures": killed * n // 2, "heldout_killed": None}
              for n in (1, 2)] + [final]
    write_json(folder / "complete.json", {"final": final})
    write_json(folder / "metrics.json", rounds)
    if policy:
        write_json(folder / "policy.json", {"history": policy})


def test_aggregate_pools_repos_with_holm_and_guards(tmp_path):
    import pytest

    from helia.controller.aggregate import aggregate, holm, load_runs

    history = [{"category": "type", "reward": r} for r in (0, 1, 1, 2)]
    for repo in ("a", "b"):
        for seed in range(6):
            _fake_run(tmp_path, repo, "guided", seed, 6 + seed % 2, history)
            _fake_run(tmp_path, repo, "one-shot", seed, 3 + seed % 2)
            _fake_run(tmp_path, repo, "random", seed, 4, [{"category": "type", "reward": 0}])
    data, synthetic = load_runs([tmp_path])
    result = aggregate(data, synthetic)
    pooled = result["pooled"]["H1_guided_vs_one_shot"]
    assert pooled["n"] == 6 and abs(pooled["mean_difference"] - 0.3) < 1e-9
    assert pooled["verdict"] == "supported" and pooled["p_holm"] >= pooled["p"]
    assert result["pooled"]["H4_guided_vs_random_late_reward"]["mean_difference"] == 1.5
    assert result["pooled"]["H1_guided_vs_repo"]["verdict"] == "insufficient evidence"
    assert result["trajectories"]["guided"]["mean_top_category_share"] == 1
    adjusted = {"x": {"p": 0.01, "ci95": [1, 2]}, "y": {"p": 0.02, "ci95": [1, 2]}}
    holm(adjusted)
    assert adjusted["x"]["p_holm"] == 0.02 and adjusted["y"]["p_holm"] == 0.02
    stopped = {"final": {"arm": "guided"}, "planned_rounds": 4,
               "rounds": [{"round": 1, "unique_failures": 2, "heldout_killed": None}]}
    from helia.controller.aggregate import _failure_auc

    assert _failure_auc(stopped) == 8  # carried forward, not 2
    _fake_run(tmp_path, "c", "guided", 0, 1, synthetic=True)
    with pytest.raises(ValueError, match="synthetic"):
        load_runs([tmp_path])
    _fake_run(tmp_path / "again", "a", "guided", 0, 1)
    with pytest.raises(ValueError, match="Duplicate"):
        load_runs([tmp_path / "a-guided-0", tmp_path / "again" / "a-guided-0"])
