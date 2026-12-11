"""Rule-based labelling of a repair edit on the paper's two axes.

* action  — insert / update / delete, taken as the inverse of the repair.
* construct — one of the nine classes of Table 1.
* module  — the multimedia module the edit falls in, or an out-of-scope label.

The rules are deliberately simple and deterministic; §4.1 of the paper reports
the manual agreement of exactly these rules (85% over a stratified sample).
"""
from __future__ import annotations

import re

CONSTRUCTS = ["assignment", "structure", "expression", "declaration",
              "instantiation", "condition", "width", "port", "timing"]

OUT_OF_SCOPE_MODULES = {"audio", "infra", "top"}

# file-level module classification, checked in order
MODULE_RULES = [
    ("entropy", re.compile(r"huff|entropy|bitstream|vld|dht|vli|range_?coder", re.I)),
    ("transform", re.compile(r"dct|idct|fft|transform", re.I)),
    ("predict", re.compile(r"predict|intra|inter|motion", re.I)),
    ("color", re.compile(r"color|colour|rgb|yuv|csc|gamma", re.I)),
    ("filter", re.compile(r"filter|sobel|gaussian|blur|edge", re.I)),
    ("buffer", re.compile(r"buffer|linebuf|fifo|ram|sram", re.I)),
    ("pipeline", re.compile(r"pipeline|stage|stream", re.I)),
    ("codec", re.compile(r"jpeg|mpeg|codec|decoder|encoder|quant", re.I)),
    ("front", re.compile(r"capture|camera|sensor|input|dma", re.I)),
    ("top", re.compile(r"top|soc|system|tb_|testbench|_tb\b", re.I)),
    ("infra", re.compile(r"uart|i2c|spi|axi|clock|reset|pll|ddr", re.I)),
]


def module_of(path: str) -> str:
    for name, rx in MODULE_RULES:
        if rx.search(path):
            return name
    return "unclassified"


def action_of(added: list[str], removed: list[str]) -> str:
    """Inverse of the repair: what the fix added is what the defect removed."""
    if added and not removed:
        return "insert"
    if removed and not added:
        return "delete"
    return "update"


def construct_of(added: list[str], removed: list[str]) -> str:
    """Nine-class construct label over the changed lines."""
    lines = added + removed
    text = "\n".join(lines)
    if not text.strip():
        return "assignment"

    if re.search(r"\b(case|endcase|default)\b", text):
        return "structure"
    if re.search(r"\b(always|posedge|negedge|or)\b", text) and "@" in text:
        return "timing"
    if re.search(r"\b(input|output|inout)\b", text) and re.search(r"\[[^\]]*:[^\]]*\]", text):
        return "port"
    if re.search(r"\b(signed|unsigned)\b", text) or re.search(r"\[[^:\]]+:\s*\w+\]", text):
        return "declaration"
    if re.search(r"^\s*\w+\s*(#\s*\(|u_\w+\s*\(|\.\w+\s*\()", text, re.M):
        return "instantiation"

    # `x <= y;` is a nonblocking assignment, not a comparison: decide by the
    # statement shape before looking at comparison operators.
    has_control = any(re.search(r"\b(if|else|while|for)\b|&&|\|\|", ln) for ln in lines)
    has_assign = any(re.match(r"\s*[\w.\[\]]+\s*(<=|=)\s*[^;=]+;", ln) for ln in lines)
    if has_control and not has_assign:
        return "condition"
    if has_assign and not has_control:
        return "assignment"

    if re.search(r"\[[^\]]*:\s*[^\]]*\]", text):
        return "width"
    if re.search(r"\b([=<>!]=|<=|=|\+|-|\*|/|%|&|\||\^|~)\b", text):
        return "assignment"
    return "expression"


def is_testbench(path: str) -> bool:
    p = path.lower()
    return ("tb_" in p or "_tb" in p or "/tb/" in p or "testbench" in p
            or p.endswith(".xdc") or p.endswith(".sdc") or p.endswith(".md"))
