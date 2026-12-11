"""The nine-class defect taxonomy of the paper, mapped onto operators.

Table 1 of the paper lists a representative operator family per class.  This
module is the single source of truth for that mapping: every schema is either a
Mantra2 upstream schema or one of ours in :mod:`inject.operators`, and the
paper's wording for each family is kept next to it so code and manuscript
cannot drift apart.
"""
from __future__ import annotations

# class -> (paper's Table 1 description, schemas)
TAXONOMY: dict[str, dict] = {
    "assignment": {
        "paper": "delete/insert assignment, <=/= flip, target swap",
        "schemas": ["NSubUpdate", "NSubInsert", "NSubDelete", "NSubMove",
                    "AssignN2B", "AssignB2N"],
        "origin": "mantra",
    },
    "structure": {
        "paper": "delete/duplicate case branch, shift case label",
        "schemas": ["CaseDelete", "CaseDuplicate", "CaseLabelShift"],
        "origin": "ours",
    },
    "expression": {
        "paper": "operator/operand/constant replace, term delete",
        "schemas": ["ExprUpdate", "ExprInsert", "ExprDelete"],
        "origin": "mantra",
    },
    "declaration": {
        "paper": "add/drop signed, narrow declared range",
        "schemas": ["SignedToggle", "DeclRangeNarrow"],
        "origin": "ours",
    },
    "instantiation": {
        "paper": "drop/swap/constify a port connection",
        "schemas": ["PortDrop", "PortSwap", "PortConstify"],
        "origin": "ours",
    },
    "condition": {
        "paper": "negate, shift bound by one, drop a conjunct",
        "schemas": ["CondNegate", "CondBoundShift", "CondDropConjunct"],
        "origin": "ours",
    },
    "width": {
        "paper": "range +/-1, part-select offset, literal width",
        "schemas": ["PartselectUpdate", "PartselectInsert", "PartselectDelete",
                    "PointerUpdate", "PointerInsert", "PointerDelete",
                    "LiteralWidthShift"],
        "origin": "mixed",
    },
    "port": {
        "paper": "flip direction, narrow an output port",
        "schemas": ["IOFlip1", "IOFlip2"],
        "origin": "mantra",
    },
    "timing": {
        "paper": "edge flip, add opposite edge, drop sensitivity entry",
        "schemas": ["EdgeFlip", "EdgeInsert", "EdgeDelete"],
        "origin": "mantra",
    },
}

# reverse index: schema -> paper class
SCHEMA_TO_CLASS = {s: c for c, entry in TAXONOMY.items() for s in entry["schemas"]}


def class_of(schema: str) -> str:
    """Paper class of a Mantra2 schema, or ``"unclassified"``."""
    return SCHEMA_TO_CLASS.get(schema, "unclassified")


def all_schemas() -> list[str]:
    return [s for entry in TAXONOMY.values() for s in entry["schemas"]]


def describe() -> list[tuple[str, str, str, int]]:
    """(class, origin, paper wording, #schemas) for printing."""
    return [(c, e["origin"], e["paper"], len(e["schemas"])) for c, e in TAXONOMY.items()]
