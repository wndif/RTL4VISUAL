"""Multi-line structure mutations: case-branch delete / duplicate / label shift."""
import re


def case_blocks(lines):
    """Return (start, end) index pairs of case ... endcase blocks."""
    blocks = []
    i = 0
    while i < len(lines):
        if re.match(r"\s*case\s*[\(\w]", lines[i]):
            j = i + 1
            while j < len(lines) and not re.match(r"\s*endcase", lines[j]):
                j += 1
            if j < len(lines):
                blocks.append((i, j))
                i = j
        i += 1
    return blocks


LABEL = re.compile(r"^\s*(default|[A-Za-z_]\w*|\d+'[dhb][0-9a-fA-FxXzZ_]+)\s*:")


def branch_starts(lines, blk):
    s, e = blk
    return [k for k in range(s + 1, e) if LABEL.match(lines[k])]


def mutate_case(lines, blk, rng):
    """Return (new_lines, info) or (None, None)."""
    s, e = blk
    starts = branch_starts(lines, blk)
    if not starts:
        return None, None
    choice = rng.randrange(3)
    b = rng.randrange(len(starts))
    a0 = starts[b]
    a1 = starts[b + 1] if b + 1 < len(starts) else e

    label = LABEL.match(lines[a0]).group(1)
    numeric = re.match(r"(\d+)'([dhb])([0-9a-fA-FxXzZ_]+)$", label)

    if choice == 0 or (choice == 2 and not numeric):
        # delete the branch
        body = lines[a0:a1]
        info = {"op": "case_branch_delete", "label": label, "lines": len(body)}
        new = lines[:a0] + lines[a1:]
        return new, info

    if choice == 1 and numeric:
        w, base, digits = numeric.group(1), numeric.group(2), numeric.group(3)
        try:
            val = int(digits, {"d": 10, "h": 16, "b": 2}[base])
        except ValueError:
            return None, None
        newlabel = "%s'%s%x" % (w, base, val + 1)
        new = list(lines)
        new[a0] = re.sub(re.escape(label) + r"\s*:", newlabel + ":", new[a0], count=1)
        return new, {"op": "case_label_shift", "label": label, "to": newlabel}

    # duplicate the branch under a fresh numeric label is not always legal: delete instead
    body = lines[a0:a1]
    return lines[:a0] + lines[a1:], {"op": "case_branch_delete", "label": label, "lines": len(body)}
