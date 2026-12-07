"""One run directory -> ordered showcase events. Reads only.

Replay calls this once on a finished run; live calls it repeatedly on a growing one and
forwards ids it has not sent. Order follows helia.controller, never file times.
"""

import re
from pathlib import Path

from helia_dashboard.data import RECORDED, Reader, build, killed

PILOT = "pilot run, not the full experiment"


def _code(reader: Reader, config: dict, base: str, rounds: int) -> list:
    """The model's reply per round, from the response cache, or None where unprovable."""
    ledger = reader.expect(f"{base}/llm-ledger.json", list, required=False) or []
    # A running arm logs the next round's call before policy.json lists that round.
    if len(ledger) == rounds + 1 and not (reader.root / base / "complete.json").is_file():
        ledger = ledger[:rounds]
    # One call per round is the only case where ledger position identifies the round.
    if len(ledger) != rounds or not config.get("cache"):
        return [None] * rounds
    cache = Path(str(config["cache"]))
    out: list[str | None] = []
    for entry in ledger:
        key = str(entry.get("cache_key")) if isinstance(entry, dict) else ""
        reply = None
        if re.fullmatch(r"[0-9a-f]{64}", key) and cache.is_dir():
            reply = Reader(cache).expect(f"{key}.json", dict, required=False)
        out.append(str(reply["text"])[:6000] if reply and reply.get("text") else None)
    return out


def _arm(reader: Reader, config: dict, seed, arm: str, add) -> None:
    base = f"seed-{seed}/{arm}"
    directory = reader.root / base
    if not directory.is_dir():
        return
    where = {"seed": seed, "arm": arm}
    add("arm_started", "select", base, {}, **where)
    metrics = reader.expect(f"{base}/metrics.json", list, required=False) or []
    by_round = {m.get("round"): m for m in metrics if isinstance(m, dict)}
    policy = reader.expect(f"{base}/policy.json", dict, required=False) or {}
    history = [h for h in policy.get("history") or [] if isinstance(h, dict)]
    generated = reader.expect(f"{base}/generated.json", dict, required=False) or {}
    accepted = {str(v).strip() for v in generated.values()}
    code = _code(reader, config, base, len(history))
    counts: dict[str, int] = dict.fromkeys(policy.get("counts") or {}, 0)
    rewards: dict[str, float] = dict.fromkeys(counts, 0.0)
    dead: set[str] = set()
    # coverup imports its tests, so its rounds have results but no policy choice to show.
    total = len(history) or sum(1 for p in directory.glob("round-*") if p.is_dir())
    for n in range(1, total + 1):
        if n not in by_round:  # round still being written
            return
        step = {**where, "round": n}
        choice = history[n - 1] if history else None
        folder = f"{base}/round-{n}"
        results = reader.expect(f"{folder}/results.json", list, required=False)
        rejected = reader.expect(f"{folder}/rejected.json", dict, required=False)
        error = reader.expect(f"{folder}/error.json", dict, required=False)
        if choice:
            add("select", "select", f"{base}/policy.json", {
                "region": choice.get("region"), "category": choice.get("category"),
                "priorities": choice.get("priorities") or {},
                "random": arm in {"random", "one-shot"}}, **step)
            text = code[n - 1]
            if results is not None and text and text.strip() not in accepted:
                text = None  # cache reply does not match what was accepted: do not guess
            add("generate", "generate", f"{base}/llm-ledger.json", {"code": text}, **step)
        if results is not None:
            outcome, reason, source = "accepted", "", f"{folder}/results.json"
        elif rejected:
            outcome, source = "invalid", f"{folder}/rejected.json"
            reason = str(rejected.get("reason"))
        elif error:
            outcome, source = "infra", f"{folder}/error.json"
            reason = str(error.get("reason"))
        else:
            outcome, source = "rejected", f"{base}/metrics.json"
            reason = "Did not pass every sandbox rerun"
        add("validate", "validate", source, {"outcome": outcome, "reason": reason[:400]}, **step)
        if results is not None:
            now = {str(r.get("mutant_id")) for r in results if killed(r)}
            add("score", "score", source,
                {"killed": sorted(now), "new": sorted(now - dead)}, **step)
            dead = now
        if choice and "reward" in choice:
            category = str(choice.get("category"))
            counts[category] = counts.get(category, 0) + 1
            rewards[category] = rewards.get(category, 0.0) + choice["reward"]
            add("reward", "reward", f"{base}/policy.json",
                {"reward": choice["reward"], "category": category}, **step)
            add("policy", "update", f"{base}/policy.json",
                {"counts": dict(counts), "rewards": dict(rewards)}, **step)
    held = reader.expect(f"{base}/heldout-results.json", list, required=False)
    if held is not None:
        add("heldout", "heldout", f"{base}/heldout-results.json", {
            "killed": sorted(str(r.get("mutant_id")) for r in held if killed(r)),
            "total": len(held)}, **where)
    done = reader.expect(f"{base}/complete.json", dict, required=False)
    if done:
        add("arm_done", "heldout", f"{base}/complete.json", {"final": done.get("final")}, **where)


def timeline(run_dir: Path) -> list[dict]:
    run_dir = Path(run_dir).resolve()
    reader = Reader(run_dir)
    manifest = reader.expect("manifest.json", dict, required=False)
    if not manifest:
        return []
    data = build(run_dir)
    config = manifest.get("config") or {}
    seeds, arms = config.get("seeds") or [], config.get("arms") or []
    model = str(config.get("model") or "")
    free = "free" in model or (config.get("backend") == "docker"
                              and config.get("input_per_million") == 0)
    events: list[dict] = []

    def add(kind, stage, source, payload, seed=None, arm=None, round=None):
        events.append({"id": f"{kind}/{seed}/{arm}/{round}", "kind": kind, "stage": stage,
                       "seed": seed, "arm": arm, "round": round, "data": payload,
                       "source": source, "tag": RECORDED})

    add("run", "index", "manifest.json", {
        "name": run_dir.name, "banner": data["banner"], "backend": config.get("backend"),
        "model": model, "seeds": seeds, "arms": arms, "reruns": config.get("reruns"),
        "pilot": PILOT if len(seeds) < 2 or free else None})
    index = reader.expect("index.json", dict, required=False)
    if index:
        add("index", "index", "index.json", {
            "files": index.get("files") or [],
            "regions": [{k: r.get(k) for k in ("id", "file", "line", "end_line", "source")}
                        for r in index.get("regions") or [] if isinstance(r, dict)][:200]})
    for seed in seeds:
        mutants = reader.expect(f"seed-{seed}/mutants.json", list, required=False)
        if mutants is None:
            continue
        add("mutants", "split", f"seed-{seed}/mutants.json", {"mutants": [
            {k: m.get(k) for k in ("id", "file", "line", "operator", "region", "split")}
            for m in mutants if isinstance(m, dict)]}, seed=seed)
        for arm in arms:
            _arm(reader, config, seed, str(arm), add)
    error = reader.expect("error.json", dict, required=False)
    if error and manifest.get("status") != "complete":
        add("failed", "report", "error.json",
            {"type": error.get("type"), "message": str(error.get("message"))[:400]})
    if data["arms"] and manifest.get("status") != "running":
        leads = []
        for path in sorted(run_dir.glob("seed-*/*/triage/*.json")):
            lead = reader.expect(reader.name(path), dict)
            if lead:
                leads.append({"file": reader.name(path), "status": lead.get("status")})
        finals = [e["data"]["final"] for e in events if e["kind"] == "arm_done"]
        cost = [f.get("cost_usd") for f in finals if isinstance(f, dict)]
        add("report", "report", "arm-summary.json, hypotheses.json", {
            "arms": data["arms"], "curves": data["curves"],
            "hypotheses": reader.expect("hypotheses.json", dict, required=False) or {},
            "cost_usd": sum(c for c in cost if isinstance(c, int | float)),
            "leads": leads, "status": manifest.get("status")})
    return events
