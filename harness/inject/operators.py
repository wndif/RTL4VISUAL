"""AST mutation operators that extend the Mantra2 operator library.

Mantra2 ships 19 operators covering assignment, expression, bit-vector and
access, timing and port edits.  The paper's taxonomy has nine classes, so fou
of them â€?structure, declaration, instantiation and condition â€?plus the
literal-width case have no counterpart upstream.  Every class below implements
the operators listed in Table 1 of the paper and plugs into Mantra2 through the
``module:`` field of a mutation-pattern entry.

All operators derive from :class:`mantra2.mutation.core.MantraOperator`: they
receive the parsed AST and the node id selected by the pattern, rewrite the
node in place, and return the AST.
"""
from __future__ import annotations

import copy

import pyverilog.vparser.ast as vast

from mantra2.mutation.core import MantraOperato


class _InPlace(MantraOperator):
    """Base class for operators that rewrite the selected node in place."""

    def mutate(self):
        self._walk(self.ast)
        return self.ast

    def _walk(self, node):
        if node is None:
            return
        if getattr(node, "nodeid", None) == self.old_nodeid:
            self.rewrite(node)
            return
        for child in node.children():
            self._walk(child)

    def rewrite(self, node):  # pragma: no cover - overridden
        raise NotImplementedErro


# --------------------------------------------------------------------------
# structure
# --------------------------------------------------------------------------

class CaseDelete(_InPlace):
    """Delete one branch of a ``case`` statement."""

    def rewrite(self, node):
        if isinstance(node, vast.CaseStatement) and len(node.items) > 1:
            node.items = list(node.items[1:])
        elif isinstance(node, vast.CaseStatement) and node.items:
            node.items = []


class CaseDuplicate(_InPlace):
    """Duplicate the first branch of a ``case`` statement."""

    def rewrite(self, node):
        if isinstance(node, vast.CaseStatement) and node.items:
            node.items = list(node.items) + [copy.deepcopy(node.items[0])]


class CaseLabelShift(_InPlace):
    """Shift the first ``case`` label by one."""

    def rewrite(self, node):
        if not isinstance(node, vast.CaseStatement) or not node.items:
            return
        cond = node.items[0].cond
        if isinstance(cond, vast.IntConst):
            cond.value = _shift_int(cond.value, +1)


# --------------------------------------------------------------------------
# declaration
# --------------------------------------------------------------------------

class SignedToggle(_InPlace):
    """Add ``signed`` to a declaration, or drop it if already present."""

    def rewrite(self, node):
        if isinstance(node, vast.Decl):
            node.signed = not getattr(node, "signed", False)


class DeclRangeNarrow(_InPlace):
    """Narrow a declared range by one bit."""

    def rewrite(self, node):
        if not isinstance(node, vast.Decl) or not node.dimensions:
            return
        width = node.dimensions[0]
        if isinstance(width, vast.Width):
            msb = _int_value(width.msb)
            if msb is not None and msb > 0:
                width.msb = vast.IntConst("%d" % (msb - 1))


# --------------------------------------------------------------------------
# instantiation
# --------------------------------------------------------------------------

class PortDrop(_InPlace):
    """Drop one port connection of an instance."""

    def rewrite(self, node):
        if isinstance(node, vast.Instance) and len(node.portlist) > 1:
            node.portlist = list(node.portlist[1:])


class PortSwap(_InPlace):
    """Swap the expressions bound to the first two ports of an instance."""

    def rewrite(self, node):
        if isinstance(node, vast.Instance) and len(node.portlist) > 1:
            a, b = node.portlist[0], node.portlist[1]
            a.argname, b.argname = b.argname, a.argname


class PortConstify(_InPlace):
    """Bind one port connection to a constant."""

    def rewrite(self, node):
        if isinstance(node, vast.Instance) and node.portlist:
            node.portlist[0].argname = vast.IntConst("0")


# --------------------------------------------------------------------------
# condition
# --------------------------------------------------------------------------

class CondNegate(_InPlace):
    """Negate the condition of an ``if`` statement."""

    def rewrite(self, node):
        if isinstance(node, vast.IfStatement):
            node.cond = vast.UnaryOperator(node.cond, "!")


class CondBoundShift(_InPlace):
    """Shift an integer bound inside a condition by one."""

    def rewrite(self, node):
        if not isinstance(node, vast.IfStatement):
            return
        for leaf in _leaves(node.cond):
            if isinstance(leaf, vast.IntConst):
                leaf.value = _shift_int(leaf.value, +1)
                return


class CondDropConjunct(_InPlace):
    """Replace ``a && b`` by ``a`` in a condition."""

    def rewrite(self, node):
        if isinstance(node, vast.IfStatement) and isinstance(node.cond, vast.Land):
            node.cond = node.cond.left


# --------------------------------------------------------------------------
# width (literal)
# --------------------------------------------------------------------------

class LiteralWidthShift(_InPlace):
    """Change the declared width of an integer literal by one."""

    def rewrite(self, node):
        if isinstance(node, vast.IntConst) and "'" in node.value:
            node.value = _shift_width(node.value, +1)


# --------------------------------------------------------------------------
# helpers
# --------------------------------------------------------------------------

def _int_value(node):
    if isinstance(node, vast.IntConst):
        try:
            return int(node.value.replace("_", ""), 0)
        except ValueError:
            return None
    return None


def _shift_int(literal, delta):
    """``8'd7`` -> ``8'd8``; leaves unsized or non-integer literals alone."""
    text = literal.replace("_", "")
    if "'" not in text:
        return literal
    size, _, base = text.partition("'")
    if len(base) < 2 or base[0].lower() not in "dhb":
        return literal
    radix = {"d": 10, "h": 16, "b": 2}[base[0].lower()]
    digits = base[1:]
    try:
        value = int(digits, radix)
    except ValueError:
        return literal
    value = max(0, value + delta)
    fmt = {"d": "%d", "h": "%x", "b": ""}[base[0].lower()]
    if fmt:
        body = fmt % value
    else:
        body = bin(value)[2:]
    return "%s'%s%s" % (size, base[0], body)


def _shift_width(literal, delta):
    text = literal.replace("_", "")
    if "'" not in text:
        return literal
    size, _, base = text.partition("'")
    if not size.isdigit():
        return literal
    return "%d'%s" % (max(1, int(size) + delta), base)


def _leaves(node):
    if node is None:
        return
    children = list(node.children())
    if not children:
        yield node
    for child in children:
        yield from _leaves(child)
