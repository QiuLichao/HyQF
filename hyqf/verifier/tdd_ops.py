"""Operations on TDDs used for tensor contraction.

All operations build their nodes through :class:`TddFactory`, so whatever the
computation path, the result is the *canonical* TDD of the tensor: two equal
tensors have the same root object (see :meth:`Tdd.same`).  That is what makes
structural equality usable as tensor equality, as the equivalence-checking
algorithms require.

* :func:`mul`   pointwise product of two tensors (aligned on the global order);
* :func:`sum_out` sums a tensor over one index (tracing it out);
* :func:`add`   pointwise addition, needed by ``sum_out``;
* :func:`relabel` renames positions (used when a gate tensor is placed into
  the global index space).
"""
from __future__ import annotations

import itertools
from typing import Mapping

from hyqf.verifier.gaussian import CvSequence
from hyqf.verifier.tdd import (
    DEFAULT_FACTORY,
    TERMINAL,
    CvLeaf,
    CvPayloadError,
    Tdd,
    TddFactory,
    TddNode,
    build_tensor,
)


def _is_leaf(node) -> bool:
    return node is TERMINAL or isinstance(node, CvLeaf)


def _leaf_sequence(node) -> CvSequence:
    return node.sequence if isinstance(node, CvLeaf) else CvSequence()


def _same_leaf(left, right) -> bool:
    if left is right:
        return True
    if isinstance(left, CvLeaf) and isinstance(right, CvLeaf):
        return left.sequence == right.sequence
    return False


def has_payload(tdd: Tdd) -> bool:
    visited: set[int] = set()
    stack = [tdd.root]
    while stack:
        node = stack.pop()
        if node is TERMINAL or id(node) in visited:
            continue
        visited.add(id(node))
        if isinstance(node, CvLeaf):
            return True
        stack.append(node.low)
        stack.append(node.high)
    return False


def apply_payload(tdd: Tdd, sequence: CvSequence, factory: TddFactory | None = None) -> Tdd:
    """Compose ``sequence`` after every leaf payload of ``tdd``."""
    factory = factory or DEFAULT_FACTORY
    if not len(sequence):
        return tdd

    def go(current: Tdd) -> Tdd:
        if current.weight == 0:
            return current
        if current.root is TERMINAL:
            return Tdd(current.weight, factory.leaf(sequence))
        if isinstance(current.root, CvLeaf):
            combined = CvSequence(current.root.sequence.ops + sequence.ops)
            return Tdd(current.weight, factory.leaf(combined))
        low = go(Tdd(current.weight * current.root.low_weight, current.root.low))
        high = go(Tdd(current.weight * current.root.high_weight, current.root.high))
        factor, node = factory.node(
            current.root.index, low.weight, low.root, high.weight, high.root
        )
        return Tdd(factor, node)

    return go(tdd)


def prepend_payload(tdd: Tdd, sequence: CvSequence, factory: TddFactory | None = None) -> Tdd:
    """Compose ``sequence`` before every leaf payload of ``tdd``."""
    factory = factory or DEFAULT_FACTORY
    if not len(sequence):
        return tdd

    def go(current: Tdd) -> Tdd:
        if current.weight == 0:
            return current
        if current.root is TERMINAL:
            return Tdd(current.weight, factory.leaf(sequence))
        if isinstance(current.root, CvLeaf):
            combined = CvSequence(sequence.ops + current.root.sequence.ops)
            return Tdd(current.weight, factory.leaf(combined))
        low = go(Tdd(current.weight * current.root.low_weight, current.root.low))
        high = go(Tdd(current.weight * current.root.high_weight, current.root.high))
        factor, node = factory.node(
            current.root.index, low.weight, low.root, high.weight, high.root
        )
        return Tdd(factor, node)

    return go(tdd)


def relabel(tdd: Tdd, mapping: Mapping[int, int], factory: TddFactory | None = None) -> Tdd:
    """Rename every node index through ``mapping`` (must stay increasing)."""
    factory = factory or DEFAULT_FACTORY

    def go(current: Tdd) -> Tdd:
        if _is_leaf(current.root):
            return Tdd(current.weight, current.root)
        low = go(Tdd(current.weight * current.root.low_weight, current.root.low))
        high = go(Tdd(current.weight * current.root.high_weight, current.root.high))
        factor, node = factory.node(
            mapping[current.root.index], low.weight, low.root, high.weight, high.root
        )
        return Tdd(factor, node)

    return go(tdd)


def labels_of(tdd: Tdd) -> set[int]:
    seen: set[int] = set()
    visited: set[int] = set()
    stack = [tdd.root]
    while stack:
        node = stack.pop()
        if node is TERMINAL or isinstance(node, CvLeaf) or id(node) in visited:
            continue
        visited.add(id(node))
        seen.add(node.index)
        stack.append(node.low)
        stack.append(node.high)
    return seen


def reorder(tdd: Tdd, order: tuple[int, ...]) -> Tdd:
    """Rebuild the tensor with its indices in ``order``.

    The result is canonical for the new index order, which is what makes two
    programs with different construction orders comparable.  Implemented by
    enumeration, so it is meant for the small tensors of the verifier.
    """
    order = tuple(order)
    if has_payload(tdd):
        raise ValueError("reorder does not support CV payloads; use reorder_with_payloads")
    if set(order) != labels_of(tdd):
        raise ValueError("reorder must cover exactly the tensor labels")
    size = max(order) + 1 if order else 1
    values: dict[tuple[int, ...], complex] = {}
    for bits in itertools.product((0, 1), repeat=len(order)):
        assignment = [0] * size
        for position, label in enumerate(order):
            assignment[label] = bits[position]
        value = tdd.evaluate(assignment)
        if value != 0:
            values[bits] = value
    return build_tensor((2,) * len(order), values)


def reorder_with_payloads(tdd: Tdd, order: tuple[int, ...], factory: TddFactory | None = None) -> Tdd:
    """Reorder a tensor whose leaves carry CV payloads."""
    factory = factory or DEFAULT_FACTORY
    order = tuple(order)
    if set(order) != labels_of(tdd):
        raise ValueError("reorder must cover exactly the tensor labels")
    size = max(order) + 1 if order else 1
    data: dict[tuple[int, ...], tuple[complex, object]] = {}
    for bits in itertools.product((0, 1), repeat=len(order)):
        assignment = [0] * size
        for position, label in enumerate(order):
            assignment[label] = bits[position]
        data[bits] = (tdd.evaluate(assignment), tdd.payload(assignment))

    def build(prefix: tuple[int, ...], level: int) -> tuple[complex, object]:
        if level == len(order):
            value, payload = data[prefix]
            if value == 0:
                return 0j, TERMINAL
            leaf = factory.leaf(payload) if payload is not None and len(payload) else TERMINAL
            return value, leaf
        low = build(prefix + (0,), level + 1)
        high = build(prefix + (1,), level + 1)
        return factory.node(level, low[0], low[1], high[0], high[1])

    weight, root = build((), 0)
    return Tdd(weight, root)


def mul(a: Tdd, b: Tdd, factory: TddFactory | None = None, _memo: dict | None = None) -> Tdd:
    """Pointwise product of two tensors over the same global order."""
    factory = factory or DEFAULT_FACTORY
    if _memo is None:
        _memo = {}
    if a.weight == 0 or b.weight == 0:
        return Tdd(0j, TERMINAL)
    key = (id(a.root), a.weight, id(b.root), b.weight)
    if key in _memo:
        return _memo[key]

    if _is_leaf(a.root) or _is_leaf(b.root):
        if _is_leaf(a.root) and _is_leaf(b.root):
            sequence = CvSequence(_leaf_sequence(b.root).ops + _leaf_sequence(a.root).ops)
            leaf = factory.leaf(sequence) if len(sequence) else TERMINAL
            result = Tdd(a.weight * b.weight, leaf)
        elif _is_leaf(a.root):
            payload = apply_payload(b, _leaf_sequence(a.root), factory)
            result = Tdd(a.weight * b.weight, payload.root)
        else:
            payload = apply_payload(a, _leaf_sequence(b.root), factory)
            result = Tdd(a.weight * b.weight, payload.root)
        _memo[key] = result
        return result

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
                factory,
                _memo,
            )
            high = mul(
                Tdd(a.weight * a.root.high_weight, a.root.high),
                Tdd(b.weight * b.root.high_weight, b.root.high),
                factory,
                _memo,
            )
        elif ia < ib:
            low = mul(Tdd(a.weight * a.root.low_weight, a.root.low), b, factory, _memo)
            high = mul(Tdd(a.weight * a.root.high_weight, a.root.high), b, factory, _memo)
        else:
            result = mul(b, a, factory, _memo)
            _memo[key] = result
            return result
        factor, node = factory.node(ia, low.weight, low.root, high.weight, high.root)
        result = Tdd(factor, node)

    _memo[key] = result
    return result


def add(a: Tdd, b: Tdd, factory: TddFactory | None = None, _memo: dict | None = None) -> Tdd:
    """Pointwise sum of two tensors."""
    factory = factory or DEFAULT_FACTORY
    if _memo is None:
        _memo = {}
    if a.weight == 0:
        return b
    if b.weight == 0:
        return a
    key = (id(a.root), a.weight, id(b.root), b.weight)
    if key in _memo:
        return _memo[key]

    if _is_leaf(a.root) or _is_leaf(b.root):
        if _is_leaf(a.root) and _is_leaf(b.root):
            if not _same_leaf(a.root, b.root):
                raise CvPayloadError("cannot add tensors with different CV leaves")
            leaf = a.root if a.root is not TERMINAL else b.root
            result = Tdd(a.weight + b.weight, leaf)
        elif _is_leaf(a.root):
            if a.root is not TERMINAL:
                raise CvPayloadError("cannot add a CV leaf to a branching tensor")
            result = _add_const(b, a.weight, factory)
        else:
            if b.root is not TERMINAL:
                raise CvPayloadError("cannot add a CV leaf to a branching tensor")
            result = _add_const(a, b.weight, factory)
        _memo[key] = result
        return result

    if a.root is TERMINAL and b.root is TERMINAL:
        result = Tdd(a.weight + b.weight, TERMINAL)
    elif a.root is TERMINAL:
        result = _add_const(b, a.weight, factory)
    elif b.root is TERMINAL:
        result = _add_const(a, b.weight, factory)
    else:
        ia, ib = a.root.index, b.root.index
        if ia == ib:
            low = add(
                Tdd(a.weight * a.root.low_weight, a.root.low),
                Tdd(b.weight * b.root.low_weight, b.root.low),
                factory,
                _memo,
            )
            high = add(
                Tdd(a.weight * a.root.high_weight, a.root.high),
                Tdd(b.weight * b.root.high_weight, b.root.high),
                factory,
                _memo,
            )
        elif ia < ib:
            low = add(Tdd(a.weight * a.root.low_weight, a.root.low), b, factory, _memo)
            high = add(Tdd(a.weight * a.root.high_weight, a.root.high), b, factory, _memo)
        else:
            result = add(b, a, factory, _memo)
            _memo[key] = result
            return result
        factor, node = factory.node(ia, low.weight, low.root, high.weight, high.root)
        result = Tdd(factor, node)

    _memo[key] = result
    return result


def sum_out(td: Tdd, position: int, factory: TddFactory | None = None) -> Tdd:
    """Trace out one index: ``R(...) = sum_{x=0,1} T(..., x, ...)``."""
    factory = factory or DEFAULT_FACTORY

    if _is_leaf(td.root):
        return Tdd(2 * td.weight, td.root)

    index = td.root.index
    if index == position:
        low = Tdd(td.weight * td.root.low_weight, td.root.low)
        high = Tdd(td.weight * td.root.high_weight, td.root.high)
        return add(low, high, factory)
    if index < position:
        low = sum_out(Tdd(td.weight * td.root.low_weight, td.root.low), position, factory)
        high = sum_out(Tdd(td.weight * td.root.high_weight, td.root.high), position, factory)
        factor, node = factory.node(index, low.weight, low.root, high.weight, high.root)
        return Tdd(factor, node)
    # The tensor does not depend on this position: summing gives a factor 2.
    return Tdd(2 * td.weight, td.root)


def _add_const(td: Tdd, constant: complex, factory: TddFactory) -> Tdd:
    """Add a scalar to every entry of a tensor."""
    if td.root is TERMINAL:
        return Tdd(td.weight + constant, TERMINAL)
    if isinstance(td.root, CvLeaf):
        raise CvPayloadError("cannot add a scalar to a CV leaf")
    low = _add_const(Tdd(td.weight * td.root.low_weight, td.root.low), constant, factory)
    high = _add_const(Tdd(td.weight * td.root.high_weight, td.root.high), constant, factory)
    factor, node = factory.node(td.root.index, low.weight, low.root, high.weight, high.root)
    return Tdd(factor, node)


__all__ = ["add", "mul", "relabel", "sum_out", "TddNode"]
