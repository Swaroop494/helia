"""python -m helia_dashboard.trace run <config> [--live]: `helia run`, reporting each step.

Wraps Helia's methods in this process only, so src/helia and its implementation hash are
unchanged. Each step is appended to <run>/showcase-steps.jsonl as it starts or ends. A failed
write is ignored: watching must never break a run.
"""

import contextlib
import functools
import json

from helia import controller
from helia.cli import main as helia_main
from helia.executor import DockerExecutor
from helia.fakes import FakeExecutor
from helia.llm import CachedLLM
from helia.policy import Policy

STEPS = "showcase-steps.jsonl"
now: dict = {}  # the arm being run: file, seed, arm, round


def say(stage: str, text: str, **extra) -> None:
    if not now:
        return
    step = {k: now[k] for k in ("seed", "arm", "round")} | {"stage": stage, "text": text} | extra
    with contextlib.suppress(OSError), now["file"].open("a", encoding="utf-8") as out:
        out.write(json.dumps(step) + "\n")


def wrap(owner, name: str, around) -> None:
    original = getattr(owner, name)
    setattr(owner, name, functools.wraps(original)(
        lambda *args, **kwargs: around(original, *args, **kwargs)))


def arm_run(original, config, index, mutants, executor, arm, seed, directory, *args, **kwargs):
    now.update(file=directory.parent.parent / STEPS, seed=seed, arm=str(arm), round=0,
               sandbox=0, scoring=False, reruns=config.reruns)
    try:
        return original(config, index, mutants, executor, arm, seed, directory, *args, **kwargs)
    finally:
        now.clear()


def choose(original, self, *args, **kwargs):
    region, category = original(self, *args, **kwargs)
    if now:
        now.update(round=now["round"] + 1, sandbox=0)
        say("select", f"Chose {region.id}, looking for {category} bugs.", region=region.id)
    return region, category


def complete(original, self, *args, **kwargs):
    say("generate", "Waiting for the model to answer…")
    reply = original(self, *args, **kwargs)
    say("generate", "The model answered.", code=reply.text[:6000])
    return reply


def execute(original, self, *args, **kwargs):
    if not now or now["scoring"]:  # evaluate() calls run() once per mutant
        return original(self, *args, **kwargs)
    now["sandbox"] += 1
    what = f"Sandbox run {now['sandbox']} of {now['reruns']}"
    what += " on the original tests" if not now["round"] else " with the new test"
    say("validate", f"{what}: started.", sandbox=f"{what}…")
    result = original(self, *args, **kwargs)
    say("validate", f"{what}: {result.outcome}.", sandbox=f"{what}: {result.outcome}")
    return result


def evaluate(original, self, root, generated, mutants, baseline):
    held = any(m.split == "heldout" for m in mutants)
    stage = "heldout" if held else "score"
    say(stage, f"Running the tests against {len(mutants)} mutants…")
    if not now:
        return original(self, root, generated, mutants, baseline)
    now["scoring"] = True
    try:
        results = original(self, root, generated, mutants, baseline)
    finally:
        now["scoring"] = False
    say(stage, f"Finished running {len(mutants)} mutants.")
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
