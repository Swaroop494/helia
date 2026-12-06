"""Cross-repository aggregation: paired seed bootstrap, Holm correction, H2/H4 trajectories."""

import json
import random
import statistics
from collections import Counter
from pathlib import Path

from helia.io import write_json

RESAMPLES = 2000
MIN_SEEDS = 5  # fewer paired seeds give a degenerate bootstrap


def load_runs(paths: list[Path]) -> tuple[dict, bool]:
    """Return {repo: {arm: {seed: entry}}} and whether the data is synthetic."""
    dirs = []
    for path in paths:
        dirs += [path] if (path / "manifest.json").exists() else sorted(
            p.parent for p in path.glob("*/manifest.json")
        )
    if not dirs:
        raise ValueError("No run folders with a manifest found")
    data: dict = {}
    synthetic = set()
    hashes: dict[str, str] = {}
    for run in dirs:
        try:
            manifest = json.loads((run / "manifest.json").read_text())
            synthetic.add(bool(manifest["synthetic"]))
            repo = Path(manifest["config"]["repo"]).name
            if hashes.setdefault(repo, manifest["target_hash"]) != manifest["target_hash"]:
                raise ValueError(f"{repo} appears with two different target contents")
            for done in run.glob("seed-*/*/complete.json"):
                final = json.loads(done.read_text())["final"]
                policy = done.parent / "policy.json"
                slot = data.setdefault(repo, {}).setdefault(final["arm"], {})
                if final["seed"] in slot:
                    raise ValueError(f"Duplicate result: {repo} {final['arm']} seed {final['seed']}")
                slot[final["seed"]] = {
                    "final": final,
                    "planned_rounds": manifest["config"]["rounds"],
                    "rounds": json.loads((done.parent / "metrics.json").read_text()),
                    "policy": json.loads(policy.read_text()) if policy.exists() else None,
                }
        except (KeyError, OSError, json.JSONDecodeError) as exc:
            raise ValueError(f"Unreadable run folder {run}: {exc!r}") from exc
    if len(synthetic) > 1:
        raise ValueError("Refusing to aggregate synthetic and measured runs together")
    return data, synthetic.pop()


def _score(e):
    f = e["final"]
    return f["heldout_killed"] / f["heldout_total"] if f["heldout_total"] else None


def _efficiency(e):
    f = e["final"]
    return f["heldout_killed"] / f["cost_usd"] if f["cost_usd"] > 0 else None


def _failure_curve(e) -> list[int]:
    """Unique failures after each planned round; an arm stopped early keeps its last count."""
    # Generation rounds only: the last record adds held-out results to the final round.
    seen = {r["round"]: r["unique_failures"] for r in e["rounds"]
            if r["round"] >= 1 and r["heldout_killed"] is None}
    curve, last = [], 0
    for n in range(1, e["planned_rounds"] + 1):
        last = seen.get(n, last)
        curve.append(last)
    return curve


def _failure_auc(e):
    return sum(_failure_curve(e)) if e["final"]["arm"] != "repo" else None


def _late_reward(e):
    rewards = [h["reward"] for h in (e["policy"] or {}).get("history", []) if "reward" in h]
    return statistics.mean(rewards[len(rewards) // 2:]) if rewards else None


HYPOTHESES = {
    "H1_guided_vs_one_shot": ("guided", "one-shot", _score),
    "H1_guided_vs_repo": ("guided", "repo", _score),
    "H2_failure_discovery_auc": ("guided", "one-shot", _failure_auc),
    "H3_coverage": ("guided", "repo", lambda e: e["final"]["coverage"]),
    "H4_guided_vs_random_score": ("guided", "random", _score),
    "H4_guided_vs_random_late_reward": ("guided", "random", _late_reward),
    "H5_kills_per_dollar": ("guided", "coverup", _efficiency),
}


def bootstrap_difference(diffs: list[float], seed: int = 0) -> dict:
    """Paired bootstrap of the mean difference; p is two-sided with add-one smoothing."""
    if len(diffs) < MIN_SEEDS:
        return {"n": len(diffs), "verdict": "insufficient evidence"}
    rng = random.Random(seed)
    means = sorted(
        statistics.mean(rng.choices(diffs, k=len(diffs))) for _ in range(RESAMPLES)
    )
    below, above = sum(m <= 0 for m in means), sum(m >= 0 for m in means)
    return {
        "n": len(diffs),
        "mean_difference": statistics.mean(diffs),
        "ci95": [means[49], means[1949]],
        "p": min(1.0, 2 * (min(below, above) + 1) / (RESAMPLES + 1)),
    }


def holm(results: dict) -> None:
    """Adjust p-values in place across one family of tests and set final verdicts."""
    testable = sorted((r["p"], name) for name, r in results.items() if "p" in r)
    running = 0.0
    for rank, (p, name) in enumerate(testable):
        running = max(running, min(1.0, (len(testable) - rank) * p))
        result = results[name]
        result["p_holm"] = running
        low, high = result["ci95"]
        result["verdict"] = (
            "supported" if low > 0 and running < 0.05
            else "not supported" if high < 0 and running < 0.05
            else "inconclusive"
        )


def _seed_diffs(per_arm: dict, a: str, b: str, measure) -> dict[int, float]:
    def values(arm):
        found = ((s, measure(e)) for s, e in per_arm.get(arm, {}).items())
        return {s: v for s, v in found if v is not None}

    left, right = values(a), values(b)
    return {s: left[s] - right[s] for s in left.keys() & right.keys()}


def aggregate(data: dict, synthetic: bool) -> dict:
    per_repo: dict = {}
    pooled_inputs: dict[str, list] = {name: [] for name in HYPOTHESES}
    for repo, per_arm in sorted(data.items()):
        results = {}
        for name, (a, b, measure) in HYPOTHESES.items():
            diffs = _seed_diffs(per_arm, a, b, measure)
            pooled_inputs[name].append(diffs)
            results[name] = bootstrap_difference([diffs[s] for s in sorted(diffs)])
        holm(results)
        per_repo[repo] = results
    # Pooled: one difference per seed, averaged over repositories that have that seed.
    pooled = {}
    for name, per_repo_diffs in pooled_inputs.items():
        seeds = sorted(set.intersection(*(set(d) for d in per_repo_diffs)) if per_repo_diffs else set())
        pooled[name] = (
            bootstrap_difference([statistics.mean(d[s] for d in per_repo_diffs) for s in seeds])
            if len(data) >= 2 else {"n": 0, "verdict": "insufficient evidence: needs 2+ repositories"}
        )
    holm(pooled)
    if synthetic:
        for results in [*per_repo.values(), pooled]:
            for result in results.values():
                result["verdict"] = "synthetic data; no research conclusion"
    return {
        "schema_version": 1,
        "synthetic": synthetic,
        "repositories": sorted(data),
        "seeds": {r: {a: sorted(s) for a, s in arms.items()} for r, arms in sorted(data.items())},
        "pooled": pooled,
        "per_repository": per_repo,
        "trajectories": trajectories(data),
        "method": (
            "Per-seed paired differences (at least 5 seeds). Pooled differences average repositories over "
            "seeds present in every repository; repository variance is not modelled, so a pooled "
            "verdict is not a claim of generality - read the per-repository tables. "
            f"{RESAMPLES} bootstrap resamples; two-sided p; Holm correction within each family "
            "of the listed hypotheses; the interval is not widened for multiplicity, so a verdict needs "
            "both an interval excluding zero and a Holm p below 0.05. Per-repository tables are "
            "corrected separately and are exploratory."
        ),
    }


def trajectories(data: dict) -> dict:
    """Mean unique failures per round and policy category concentration, by arm."""
    arms: dict = {}
    for per_arm in data.values():
        for arm, seeds in per_arm.items():
            for entry in seeds.values():
                bucket = arms.setdefault(arm, {"failures": {}, "shares": []})
                for n, count in enumerate(_failure_curve(entry), 1):
                    bucket["failures"].setdefault(n, []).append(count)
                choices = Counter(h["category"] for h in (entry["policy"] or {}).get("history", []))
                if choices:
                    bucket["shares"].append(max(choices.values()) / sum(choices.values()))
    return {
        arm: {
            "mean_unique_failures_by_round": {
                str(n): statistics.mean(v) for n, v in sorted(b["failures"].items())
            },
            "mean_top_category_share": statistics.mean(b["shares"]) if b["shares"] else None,
        }
        for arm, b in sorted(arms.items())
    }


def write_aggregate(paths: list[Path], output: Path) -> Path:
    data, synthetic = load_runs(paths)
    result = aggregate(data, synthetic)
    output.mkdir(parents=True, exist_ok=True)
    write_json(output / "aggregate.json", result)
    lines = [
        "# Helia cross-repository summary",
        "",
        "SYNTHETIC DEMO - NOT RESEARCH EVIDENCE" if synthetic else "Measured Docker experiments",
        "",
        f"Repositories: {', '.join(result['repositories'])}",
        "",
        result["method"],
        "",
    ]
    for scope, results in [("Pooled", result["pooled"]), *result["per_repository"].items()]:
        lines += [f"## {scope}", "", "| Hypothesis | n | Mean diff | 95% CI | p (Holm) | Verdict |",
                  "|---|---|---|---|---|---|"]
        for name, r in results.items():
            ci = r.get("ci95")
            lines.append(
                f"| {name} | {r['n']} | "
                f"{r['mean_difference']:.4f} | [{ci[0]:.4f}, {ci[1]:.4f}] | {r['p_holm']:.4f} | "
                f"{r['verdict']} |" if "p_holm" in r else f"| {name} | {r['n']} | - | - | - | {r['verdict']} |"
            )
        lines.append("")
    lines += [
        "## Trajectories",
        "",
        "Mean unique failure signatures per round and the mean share of policy choices going to "
        "the most-chosen category. A guided share well above random's suggests the bandit "
        "concentrates on rewarded categories; it does not prove that concentration caused gains.",
        "",
        "```json",
        json.dumps(result["trajectories"], indent=2),
        "```",
    ]
    (output / "aggregate.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return output / "aggregate.md"
