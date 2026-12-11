"""Repair mining: GitHub queries -> labelled corpus (paper §5.1).

Run the miner as a module:

    python -m miner.mine --local ~/repos --out corpus
"""
from __future__ import annotations

from .queries import build_queries

__all__ = ["build_queries"]
