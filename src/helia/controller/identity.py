"""Run identity inputs that work from a source checkout or an installed wheel."""

import re
from importlib import metadata
from pathlib import Path

import contracts
import helia
from helia.io import digest, tree_hash

TOOL_ROOT = Path(helia.__file__).resolve().parents[2]


def source_checkout() -> Path | None:
    """The Helia repository root, or None when installed (never borrow a parent repo's tags)."""
    return TOOL_ROOT if (TOOL_ROOT / "src" / "helia").is_dir() else None


def _dependencies() -> str:
    root = source_checkout()
    if root and (root / "uv.lock").is_file():
        return (root / "uv.lock").read_text()
    names = (
        re.split(r"[^A-Za-z0-9_.-]", requirement, maxsplit=1)[0]
        for requirement in metadata.requires("helia-testing") or []
        if "extra ==" not in requirement
    )
    return "\n".join(sorted(f"{name}=={metadata.version(name)}" for name in names))


def implementation_hash() -> str:
    return digest(
        [
            tree_hash(Path(helia.__file__).parent),
            tree_hash(Path(contracts.__file__).parent),
            _dependencies(),
        ]
    )
