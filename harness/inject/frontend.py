"""Patched PyVerilog front end and the Mantra2 bridge.

Two jobs:

* apply Mantra2's bundled PyVerilog compatibility files, which is what the
  paper calls the "patched PyVerilog front end" — stock PyVerilog 1.2.1 does
  not carry the node ids the operators rely on;
* merge Mantra2's 19 upstream schemas with our own (``patterns_extra.yaml``)
  into one pattern file the engine can consume.
"""
from __future__ import annotations

import tempfile
from pathlib import Path

import yaml

from mantra2.operators import DEFAULT_PATTERNS, load_patterns
from mantra2.pyverilog_patch import apply_patch, check_patch_state

HERE = Path(__file__).resolve().parent
EXTRA_PATTERNS = HERE / "patterns_extra.yaml"


def ensure_patch(verbose: bool = False) -> bool:
    """Apply the bundled PyVerilog patch if the installed copy differs.

    Returns True when files were written.  Idempotent: a second call is a
    no-op once the installed ``pyverilog`` matches the bundled files.
    """
    state = check_patch_state()
    missing = [name for name, _, ok in state if not ok]
    if not missing:
        return False
    apply_patch(confirm=True)
    if verbose:
        print("[frontend] patched pyverilog: %s" % ", ".join(missing))
    return True


def merged_patterns() -> tuple[Path, dict]:
    """Write Mantra2 patterns + ours to a temp file; return (path, mapping)."""
    base = load_patterns(DEFAULT_PATTERNS)
    extra = yaml.safe_load(EXTRA_PATTERNS.read_text(encoding="utf-8"))["patterns"]
    overlap = set(base) & set(extra)
    if overlap:
        raise ValueError("schema name clash: %s" % ", ".join(sorted(overlap)))
    base.update(extra)
    out = Path(tempfile.mkdtemp(prefix="inject-patterns-")) / "patterns.yaml"
    out.write_text(yaml.safe_dump({"patterns": base}, sort_keys=False),
                   encoding="utf-8")
    return out, base
