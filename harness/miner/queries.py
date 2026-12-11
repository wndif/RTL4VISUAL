"""The 42 GitHub queries behind the corpus.

Twelve domain terms crossed with three languages, plus six topic queries.  The
paper fixes the count at 42; keep it that way if you edit the lists.
"""
from __future__ import annotations

DOMAIN_TERMS = [
    "image signal processor",
    "jpeg decoder",
    "jpeg encoder",
    "video processing",
    "image processing fpga",
    "isp verilog",
    "huffman decoder",
    "dct verilog",
    "display controller",
    "lcd driver verilog",
    "color space converter",
    "image filter verilog",
]

LANGUAGES = ["verilog", "systemverilog", "vhdl"]

TOPIC_QUERIES = [
    "topic:fpga topic:image-processing",
    "topic:verilog topic:video",
    "topic:hardware topic:image",
    "topic:jpeg topic:fpga",
    "topic:rtl topic:multimedia",
    "topic:asic topic:image",
]


def build_queries(stars: int = 2) -> list[str]:
    """Return the 42 query strings (36 term x language + 6 topic)."""
    queries = ["%s language:%s stars:>=%d" % (term, lang, stars)
               for term in DOMAIN_TERMS for lang in LANGUAGES]
    queries += ["%s stars:>=%d" % (topic, stars) for topic in TOPIC_QUERIES]
    assert len(queries) == 42, len(queries)
    return queries
