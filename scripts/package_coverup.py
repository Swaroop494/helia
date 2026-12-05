"""Write a CoverUp bundle (seed-N.json) from one metered external run; see docs/phase3-generators.md."""

import argparse
from pathlib import Path

from helia.baselines import build_coverup_bundle
from helia.io import write_json


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repo", type=Path, help="pristine pinned target checkout")
    parser.add_argument("tests_dir", type=Path, help="folder holding CoverUp's test_*.py files")
    parser.add_argument("out_dir", type=Path, help="bundle folder named by coverup_bundle")
    parser.add_argument("--seed", type=int, required=True)
    parser.add_argument("--model", required=True, help="must equal the experiment config model")
    parser.add_argument("--coverup-version", required=True)
    parser.add_argument("--cost-usd", type=float, required=True, help="billed cost from the Console")
    parser.add_argument("--calls", type=int, required=True, help="API requests CoverUp made")
    args = parser.parse_args()
    bundle = build_coverup_bundle(args.repo, args.tests_dir, args.seed, args.model,
                                  args.coverup_version, args.cost_usd, args.calls)
    write_json(args.out_dir / f"seed-{args.seed}.json", bundle)
    print(f"Wrote {len(bundle.tests)} test modules for seed {args.seed}, target {bundle.target_hash}")


if __name__ == "__main__":
    main()
