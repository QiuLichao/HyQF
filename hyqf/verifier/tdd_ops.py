"""Operations on TDDs used for tensor contraction.

A TDD here is a *function of labelled indices*: the node index is the
position in a global order, and a tensor may skip positions it does not
depend on.  That is exactly what contraction needs:

* :func:`mul`   pointwise product of two tensors (aligned on the global order);
* :func:`sum_out` sums a tensor over one index (tracing it out);
* :func:`add`   pointwise addition, needed by ``sum_out``;
* :func:`relabel` renames positions (used when a gate tensor is placed into
  the global index space).

The operations are not canonicalising (no hash-consing), which is fine for
drawing and for small demonstrations; the shapes and node counts are what we
want to inspect.
"""
from __future__ import annotations

from typing import Mapping

from hyqf.verifier.tdd import TERMINAL, Tdd, TddNode

Kind = TddNode | object


def relabel(tdd: Tdd, mapping: Mapping[int, int]) -> Tdd:
    """Rename every node index through ``mapping`` (must stay increasing)."""
    memo: dict[int, object] = {}

    def go(node):
        if node is TERMINAL:
            return TERMINAL
        key = id(node)
        if key in memo:
            return memo[key]
        result = TddNode(
            mapping[node.index],
            node.low_weight,
            go(node.low),
            node.high_weight,
            go(node.high),
        )
        memo[key] = result
        return result

    return Tdd(tdd.weight, go(tdd.root))


def mul(a: Tdd, b: Tdd, _memo: dict | None = None) -> Tdd:
    """Pointwise product of two tensors over the same global order."""
    if _memo is None:
        _memo = {}
    key = (id(a.root), a.weight, id(b.root), b.weight)
    if key in _memo:
        return _memo[key]

    if a.root is TERMINAL:
        result = Tdd(a.weight * b.weight, b.root)
    elif b.root is TERMINAL:
        result = Tdd(a.weight * b.weight, a.root)
    else:
        ia, ib = a.root.index, b.root.index
        if ia == ib:
            low = mul(
                Tdd(a.weight * a.root.low_weight, a.root.low),
                Tdd(b.weight * b.root.low_weight, b.root.low),
                _memo,
            )
            high = mul(
                Tdd(a.weight * a.root.high_weight, a.root.high),
                Tdd(b.weight * b.root.high_weight, b.root.high),
                _memo,
            )
            result = Tdd(1, TddNode(ia, low.weight, low.root, high.weight, high.root))
        elif ia < ib:
            low = mul(Tdd(a.weight * a.root.low_weight, a.root.low), b, _memo)
            high = mul(Tdd(a.weight * a.root.high_weight, a.root.high), b, _memo)
            result = Tdd(1, TddNode(ia, low.weight, low.root, high.weight, high.root))
        else:
            result = mul(b, a, _memo)

    _memo[key] = result
    return result


def add(a: Tdd, b: Tdd, _memo: dict | None = None) -> Tdd:
    """Pointwise sum of two tensors."""
    if _memo is None:
        _memo = {}
    key = (id(a.root), a.weight, id(b.root), b.weight)
    if key in _memo:
        return _memo[key]

    if a.root is TERMINAL and b.root is TERMINAL:
        result = Tdd(a.weight + b.weight, TERMINAL)
    elif a.root is TERMINAL:
        result = _add_const(b, a.weight)
    elif b.root is TERMINAL:
        result = _add_const(a, b.weight)
    else:
        ia, ib = a.root.index, b.root.index
        if ia == ib:
            low = add(
                Tdd(a.weight * a.root.low_weight, a.root.low),
                Tdd(b.weight * b.root.low_weight, b.root.low),
                _memo,
            )
            high = add(
                Tdd(a.weight * a.root.high_weight, a.root.high),
                Tdd(b.weight * b.root.high_weight, b.root.high),
                _memo,
            )
            result = Tdd(1, TddNode(ia, low.weight, low.root, high.weight, high.root))
        elif ia < ib:
            low = add(Tdd(a.weight * a.root.low_weight, a.root.low), b, _memo)
            high = add(Tdd(a.weight * a.root.high_weight, a.root.high), b, _memo)
            result = Tdd(1, TddNode(ia, low.weight, low.root, high.weight, high.root))
        else:
            result = add(b, a, _memo)

    _memo[key] = result
    return result


def sum_out(tdd: Tdd, position: int) -> Tdd:
    """Trace out one index: ``R(...) = sum_{x=0,1} T(..., x, ...)``."""
    if tdd.root is TERMINAL:
        return Tdd(2 * tdd.weight, TERMINAL)

    index = tdd.root.index
    if index == position:
        low = Tdd(tdd.weight * tdd.root.low_weight, tdd.root.low)
        high = Tdd(tdd.weight * tdd.root.high_weight, tdd.root.high)
        return add(low, high)
    if index < position:
        low = sum_out(Tdd(tdd.weight * tdd.root.low_weight, tdd.root.low), position)
        high = sum_out(Tdd(tdd.weight * tdd.root.high_weight, tdd.root.high), position)
        return Tdd(1, TddNode(index, low.weight, low.root, high.weight, high.root))
    # The tensor does not depend on this position: summing gives a factor 2.
    return Tdd(2 * tdd.weight, tdd.root)


def _add_const(tdd: Tdd, constant: complex) -> Tdd:
    """Add a scalar to every entry of a tensor."""
    if tdd.root is TERMINAL:
        return Tdd(tdd.weight + constant, TERMINAL)
    low = _add_const(Tdd(tdd.weight * tdd.root.low_weight, tdd.root.low), constant)
    high = _add_const(Tdd(tdd.weight * tdd.root.high_weight, tdd.root.high), constant)
    return Tdd(1, TddNode(tdd.root.index, low.weight, low.root, high.weight, high.root))
