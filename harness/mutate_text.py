"""Pattern-based RTL mutation operators covering the nine defect classes.

Each operator rewrites one line of Verilog source text.  The operators are
deliberately simple and deterministic: the goal is a reproducible defect, not a
complete fault model.
"""
import random
import re

# ---------------------------------------------------------------- helpers


def _find(rx, lines):
    return [i for i, l in enumerate(lines) if re.search(rx, l)]


def _sub1(pat, rep, s):
    return re.sub(pat, rep, s, count=1)


# ---------------------------------------------------------------- operators


def op_assignment(lines, i, rng):
    l = lines[i]
    v = rng.randrange(3)
    if v == 0:
        if "<=" in l:
            return _sub1(r"<=", "=", l)
        if re.search(r"(?<![<>=!])=(?!=)", l):
            return re.sub(r"(?<![<>=!])=(?!=)", "<=", l, count=1)
    if v == 1:
        return re.sub(r"=.*;", "= 0;", l, count=1) if "=" in l else ";"
    return re.sub(r";\s*$", " + 1;", l) if "=" in l else l


def op_structure(lines, i, rng):
    l = lines[i]
    v = rng.randrange(3)
    m = re.search(r"(\d*'[dhb][0-9a-fA-FxXzZ_]+)\s*:", l)
    if v == 0 and m:
        return l[: m.start(1)] + "; " + l[m.end():]
    if v == 1 and m:
        return l[: m.end()] + " " + l[m.start():]
    if m:
        tok = m.group(1)
        mm = re.match(r"(\d*)'([dhb])([0-9a-fA-FxXzZ_]+)", tok)
        if mm:
            try:
                val = int(mm.group(3), {"d": 10, "h": 16, "b": 2}[mm.group(2)])
            except ValueError:
                return l
            new = "%s'%s%x" % (mm.group(1), mm.group(2), (val + 1) % 16)
            return l[: m.start(1)] + new + l[m.end(1):]
    return l


def op_expression(lines, i, rng):
    l = lines[i]
    if "=" not in l:
        return l
    head, _, rhs = l.partition("=")
    v = rng.randrange(3)
    if v == 0:
        for a, b in (("+", "-"), ("&", "|"), ("|", "&"), ("*", "+")):
            if a in rhs:
                return head + "=" + rhs.replace(a, b, 1)
        return l
    if v == 1:
        m = re.search(r"([\w\[\]:']+)\s*([+\-&|^])\s*([\w\[\]:']+)", rhs)
        if m:
            return head + "=" + rhs[: m.start()] + m.group(1) + rhs[m.end():]
        return l
    rhs2 = re.sub(r"\b\d+'[dhb][0-9a-fA-F]+\b", "0", rhs, count=1)
    return head + "=" + rhs2


def op_declaration(lines, i, rng):
    l = lines[i]
    v = rng.randrange(3)
    if v == 0 and not re.search(r"\bsigned\b", l):
        return re.sub(r"\b(reg|wire)\b", r"\1 signed", l, count=1)
    if v == 1:
        return re.sub(r"\bsigned\s+", "", l, count=1)
    m = re.search(r"\[\s*(\d+)\s*:\s*(\d+)\s*\]", l)
    if m:
        a, b = int(m.group(1)), int(m.group(2))
        if a > b:
            a -= 1
        else:
            b -= 1
        return l[: m.start()] + "[%d:%d]" % (max(a, 0), max(b, 0)) + l[m.end():]
    return l


def op_instantiation(lines, i, rng):
    l = lines[i]
    v = rng.randrange(3)
    if v == 0:
        return re.sub(r"\.(\w+)\s*\(\s*[^)]*\)", r".\1(0)", l, count=1)
    if v == 1 and i > 0:
        prev = lines[i - 1]
        m1 = re.search(r"\.(\w+)\s*\(\s*([^)]*)\)", l)
        m2 = re.search(r"\.(\w+)\s*\(\s*([^)]*)\)", prev)
        if m1 and m2:
            lines[i - 1] = prev[: m2.start(2)] + m1.group(2) + prev[m2.end(2):]
            return l[: m1.start(2)] + m2.group(2) + l[m1.end(2):]
        return l
    return re.sub(r"\.(\w+)\s*\(\s*[^)]*\)", r".\1()", l, count=1)


def op_condition(lines, i, rng):
    l = lines[i]
    m = re.search(r"\bif\s*\(([^)]*)\)", l)
    if not m:
        return l
    v = rng.randrange(3)
    cond = m.group(1)
    if v == 0:
        new = "!(%s)" % cond
    elif v == 1:
        new = cond
        for a, b in (("<=", "<"), (">=", ">"), ("<", "<="), (">", ">="), ("==", "!="), ("!=", "==")):
            if a in new:
                new = new.replace(a, b, 1)
                break
    else:
        new = cond.replace("&&", "||", 1) if "&&" in cond else cond + " || 1'b1"
    return l[: m.start(1)] + new + l[m.end(1):]


def op_width(lines, i, rng):
    l = lines[i]
    m = re.search(r"\[\s*(\d+)\s*:\s*(\d+)\s*\]", l)
    v = rng.randrange(2)
    if m and v == 0:
        a, b = int(m.group(1)), int(m.group(2))
        a = a - 1 if a > b else a
        return l[: m.start()] + "[%d:%d]" % (max(a, 0), b) + l[m.end():]
    m2 = re.search(r"\b(\d+)'([dhb])", l)
    if m2:
        w = int(m2.group(1))
        return l[: m2.start(1)] + str(w + 1) + l[m2.end(1):]
    return l


def op_port(lines, i, rng):
    l = lines[i]
    v = rng.randrange(2)
    if v == 0:
        if re.search(r"\binput\b", l):
            return re.sub(r"\binput\b", "output", l, count=1)
        return re.sub(r"\boutput\b", "input", l, count=1)
    m = re.search(r"\[\s*(\d+)\s*:\s*(\d+)\s*\]", l)
    if m:
        a = int(m.group(1))
        b = int(m.group(2))
        return l[: m.start()] + "[%d:%d]" % (max(a - 1, 0), b) + l[m.end():]
    return l


def op_timing(lines, i, rng):
    l = lines[i]
    if "posedge" in l:
        return l.replace("posedge", "negedge", 1)
    if "negedge" in l:
        return l.replace("negedge", "posedge", 1)
    return l


def op_port(lines, i, rng):
    l = lines[i]
    m = re.search(r"\[\s*(\d+)\s*:\s*(\d+)\s*\]", l)
    if not m:
        return l
    a = int(m.group(1))
    b = int(m.group(2))
    return l[: m.start()] + "[%d:%d]" % (max(a - 1, 0), b) + l[m.end():]

CLASSES = {
    "assignment": (r"\b\w+\s*(<=|=)\s*[^;]+;", op_assignment),
    "structure": (r"^\s*(?:\d*'[dhb][0-9a-fA-FxXzZ_]+|[A-Za-z_]\w*)\s*:", op_structure),
    "expression": (r"=\s*[^;]+;", op_expression),
    "declaration": (r"\b(reg|wire)\b[^;]*;", op_declaration),
    "instantiation": (r"\.\w+\s*\(\s*[^)]*\)", op_instantiation),
    "condition": (r"\bif\s*\(", op_condition),
    "width": (r"\[\s*\d+\s*:\s*\d+\s*\]", op_width),
    "port": (r"\b(input|output)\b", op_port),
    "timing": (r"\b(posedge|negedge)\b|always\s*@", op_timing),
}


def candidates(lines, cls):
    rx, _ = CLASSES[cls]
    return _find(rx, lines)


def mutate_text(src_lines, cls, idx, seed=0):
    """Return (mutated_lines, info) for class ``cls`` at candidate ``idx``."""
    rng = random.Random(seed)
    _, fn = CLASSES[cls]
    lines = list(src_lines)
    new = fn(lines, idx, rng)
    if new == lines[idx]:
        return None, None
    lines[idx] = new
    return lines, {"class": cls, "line": idx + 1, "before": src_lines[idx].rstrip(), "after": new.rstrip()}
