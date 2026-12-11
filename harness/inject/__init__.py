"""AST-level defect injection for RTL4VISUAL.

The package wraps Mantra2 twice over: it applies Mantra2's bundled PyVerilog
compatibility files (the "patched front end"), and it registers our own
operators in Mantra2's pattern catalogue so that the nine classes of the paper
are all reachable from one engine.
"""
from __future__ import annotations

from .frontend import ensure_patch, merged_patterns
from .taxonomy import TAXONOMY, all_schemas, class_of

__all__ = ["ensure_patch", "merged_patterns", "TAXONOMY", "all_schemas", "class_of"]
