"""python -m helia_dashboard.trace run <config> [--live]: `helia run`, reporting each step.

Wraps Helia's methods in this process only, so src/helia and its implementation hash are
unchanged. Each step is appended to <run>/showcase-steps.jsonl as it starts or ends. A failed
write is ignored: watching must never break a run.
"""

import contextlib
import functools
import itertools
import json
import threading

from helia import controller
from helia.analysis import killed
from helia.cli import main as helia_main
from helia.executor import DockerExecutor
from helia.fakes import FakeExecutor
from helia.llm import CachedLLM
from helia.policy import Policy
from helia_dashboard.timeline import module_source

STEPS = "showcase-steps.jsonl"
WORDS = {"pass": "passed", "assert_fail": "failed", "exception": "crashed", "timeout": "timed out",
         "infra_error": "could not run", "no_tests": "found no tests"}
now: dict = {}  # the arm being run: file, seed, arm, round
writing = threading.Lock()  # mutants finish on several threads


def say(stage: str, text: str, **extra) -> None:
    if not now:
        return
    step = {k: now[k] for k in ("seed", "arm", "round")} | {"stage": stage, "text": text} | extra
    with writing, contextlib.suppress(OSError), now["file"].open("a", encoding="utf-8") as out:
        out.write(json.dumps(step) + "\n")


def verdict(result) -> str:
    """The outcome in plain words, with pytest's own reason the first time it appears in a round."""
    word = WORDS.get(result.outcome, result.outcome)
    reasons = [line[1:].strip() for line in result.output.splitlines() if line.startswith("E ")]
    if result.outcome == "pass" or not reasons or reasons[0] == now.get("reason"):
        return word
    now["reason"] = reasons[0]
    return f"{word}. {reasons[0][:200].rstrip('.?')}"


def wrap(owner, name: str, around) -> None:
    original = getattr(owner, name)
    setattr(owner, name, functools.wraps(original)(
        lambda *args, **kwargs: around(original, *args, **kwargs)))


def arm_run(original, config, index, mutants, executor, arm, seed, directory, *args, **kwargs):
    now.update(file=directory.parent.parent / STEPS, seed=seed, arm=str(arm), round=0,
               sandbox=0, scoring="", reruns=config.reruns)
    try:
        return original(config, index, mutants, executor, arm, seed, directory, *args, **kwargs)
    finally:
        now.clear()


def choose(original, self, *args, **kwargs):
    region, category = original(self, *args, **kwargs)
    if now:
        now.update(round=now["round"] + 1, sandbox=0, reason="")
        say("select", f"Chose {region.id}, looking for {category} bugs.", region=region.id,
            priorities=self.history[-1]["priorities"])
    return region, category


def complete(original, self, *args, **kwargs):
    say("generate", "Waiting for the model to answer…")
    reply = original(self, *args, **kwargs)
    say("generate", "The model answered.", code=module_source(reply.text)[:6000])
    return reply


def execute(original, self, *args, **kwargs):
    if not now:
        return original(self, *args, **kwargs)
    if now["scoring"]:  # evaluate() calls run() once per mutant, and once per test subset without one
        result = original(self, *args, **kwargs)
        mutant = args[2] if len(args) > 2 else kwargs.get("mutant")
        if mutant:
            caught = killed(result)
            fate = "caught" if caught else "survived" if result.outcome == "pass" else verdict(result)
            say(now["scoring"], f"Mutant at {mutant.file}:{mutant.line}: {fate}.",
                mutant=mutant.id, killed=caught)
        else:
            say(now["scoring"], f"Test set {next(now['sets'])} on the original code: {verdict(result)}.",
                check=True)
        return result
    now["sandbox"] += 1
    extra = now["sandbox"] - now["reruns"]
    if extra > 0:  # triage looks into a test that was not accepted
        what = f"Checking why, run {extra}"
    else:
        what = f"Sandbox run {now['sandbox']} of {now['reruns']}"
        what += " on the original tests" if not now["round"] else " with the new test"
    say("validate", f"{what}: started.", sandbox=f"{what}…")
    result = original(self, *args, **kwargs)
    told = f"{what}: {verdict(result)}"
    say("validate", f"{told}.", sandbox=told)
    return result


def evaluate(original, self, root, generated, mutants, baseline):
    held = any(m.split == "heldout" for m in mutants)
    stage = "heldout" if held else "score"
    say(stage, f"Running the tests against {len(mutants)} mutants…", total=len(mutants))
    if not now:
        return original(self, root, generated, mutants, baseline)
    now.update(scoring=stage, sets=itertools.count(1))
    try:
        results = original(self, root, generated, mutants, baseline)
    finally:
        now["scoring"] = ""
    say(stage, f"Finished: {sum(map(killed, results))} of {len(mutants)} caught.", done=True)
    return results


def install() -> None:
    wrap(controller, "_run_arm", arm_run)
    wrap(Policy, "choose", choose)
    wrap(CachedLLM, "complete", complete)
    for executor in (DockerExecutor, FakeExecutor):
        wrap(executor, "run", execute)
        wrap(executor, "evaluate", evaluate)


if __name__ == "__main__":
    install()
    helia_main()
