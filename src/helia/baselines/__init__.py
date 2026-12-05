"""M7: CoverUp artifacts enter the same validation and evaluation path as other arms."""

import json
from pathlib import Path

from pydantic import Field

from contracts.models import Record
from helia.io import tree_hash


class CoverUpBundle(Record):
    target_hash: str
    seed: int
    model: str
    version: str
    cost_usd: float = Field(ge=0)
    calls: int = Field(ge=0)
    tests: dict[str, str]


def load_coverup(
    path: Path, target_hash: str, seed: int, model: str, budget_usd: float, max_calls: int
) -> CoverUpBundle:
    """Import an independently produced, metered CoverUp run; reject unfair comparisons."""
    bundle = CoverUpBundle.model_validate(json.loads((path / f"seed-{seed}.json").read_text()))
    if (bundle.target_hash, bundle.seed, bundle.model) != (target_hash, seed, model):
        raise ValueError("CoverUp provenance does not match this experiment")
    if bundle.cost_usd > budget_usd or bundle.calls > max_calls:
        raise ValueError("CoverUp exceeded the shared experiment budget")
    return bundle


def build_coverup_bundle(
    repo: Path, tests_dir: Path, seed: int, model: str, version: str, cost_usd: float, calls: int
) -> CoverUpBundle:
    """Package tests from one metered CoverUp run; repo must be the untouched pinned checkout."""
    tests = {p.name: p.read_text(encoding="utf-8") for p in sorted(tests_dir.glob("test_*.py"))}
    if not tests:
        raise ValueError(f"No test_*.py files in {tests_dir}")
    return CoverUpBundle(target_hash=tree_hash(repo), seed=seed, model=model, version=version,
                         cost_usd=cost_usd, calls=calls, tests=tests)
