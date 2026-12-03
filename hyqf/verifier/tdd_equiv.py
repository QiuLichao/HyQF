"""Equivalence checks on TDDs, following Hong et al.

The final tensor of a dynamic program carries

* the outer quantum labels (inputs and outputs), and
* the *observable* classical labels (measurement outcomes the program returns).

Two checks are provided:

``erase``
    q-equivalence: drop a classical label, requiring the tensor to be
    independent of it (both branches equal).  A ``None`` result means the
    output still depends on the outcome, so q-equivalence does not apply.

``canonical_labels``
    rename the labels to ``0..n-1`` in sorted order, so two programs that use
    different label numbers can be compared structurally.
"""
from __future__ import annotations

from hyqf.verifier.tdd import DEFAULT_FACTORY, TERMINAL, CvLeaf, Tdd, TddNode
from hyqf.verifier.tdd_ops import relabel, reorder


def restrict(tdd: Tdd, position: int, value: int) -> Tdd:
    """Fix one index to ``value`` (slicing); the label disappears."""
    if tdd.root is TERMINAL:
        return tdd
    if tdd.root.index > position:
        return tdd
    if tdd.root.index == position:
        if value == 0:
            return restrict(
                Tdd(tdd.weight * tdd.root.low_weight, tdd.root.low), position, value
            )
        return restrict(
            Tdd(tdd.weight * tdd.root.high_weight, tdd.root.high), position, value
        )
    low = restrict(Tdd(tdd.weight * tdd.root.low_weight, tdd.root.low), position, value)
    high = restrict(Tdd(tdd.weight * tdd.root.high_weight, tdd.root.high), position, value)
    factor, node = DEFAULT_FACTORY.node(
        tdd.root.index, low.weight, low.root, high.weight, high.root
    )
    return Tdd(factor, node)


def same_up_to_phase(left: Tdd, right: Tdd, tolerance: float = 1e-9) -> bool:
    """Structural equality after the canonical order, allowing a global phase.

    The factory keeps every node's weights normalised, so the global factor
    (including the phase) sits on the root; the node weights themselves must
    match exactly (within ``tolerance``).
    """
    if left.root is TERMINAL and right.root is TERMINAL:
        return _phase_equal(left.weight, right.weight, tolerance)
    if left.root is TERMINAL or right.root is TERMINAL:
        return False
    if not _phase_equal(left.weight, right.weight, tolerance):
        return False
    stack = [(left.root, right.root)]
    while stack:
        a, b = stack.pop()
        if a.index != b.index:
            return False
        if abs(a.low_weight - b.low_weight) > tolerance:
            return False
        if abs(a.high_weight - b.high_weight) > tolerance:
            return False
        for child_a, child_b in ((a.low, b.low), (a.high, b.high)):
            leaf_a = child_a is TERMINAL or isinstance(child_a, CvLeaf)
            leaf_b = child_b is TERMINAL or isinstance(child_b, CvLeaf)
            if leaf_a or leaf_b:
                if not (leaf_a and leaf_b):
                    return False
                if child_a is not child_b and not (
                    isinstance(child_a, CvLeaf)
                    and isinstance(child_b, CvLeaf)
                    and child_a.sequence == child_b.sequence
                ):
                    return False
                continue
            stack.append((child_a, child_b))
    return True


def same_shape(left: Tdd, right: Tdd, tolerance: float = 1e-9) -> bool:
    """Syntactic equality after the same canonical order (leaves compared exactly)."""
    if abs(left.weight - right.weight) > tolerance:
        return False
    stack = [(left.root, right.root)]
    while stack:
        a, b = stack.pop()
        if a is TERMINAL or b is TERMINAL:
            if a is not b:
                return False
            continue
        if isinstance(a, CvLeaf) or isinstance(b, CvLeaf):
            if not (isinstance(a, CvLeaf) and isinstance(b, CvLeaf)):
                return False
            if a.sequence != b.sequence:
                return False
            continue
        if a.index != b.index:
            return False
        if abs(a.low_weight - b.low_weight) > tolerance:
            return False
        if abs(a.high_weight - b.high_weight) > tolerance:
            return False
        stack.append((a.low, b.low))
        stack.append((a.high, b.high))
    return True


def _phase_equal(left: complex, right: complex, tolerance: float) -> bool:
    if abs(left) <= tolerance and abs(right) <= tolerance:
        return True
    if abs(left) <= tolerance or abs(right) <= tolerance:
        return False
    phase = right / left
    return abs(abs(phase) - 1.0) <= tolerance


def labels_of(tdd: Tdd) -> set[int]:
    seen: set[int] = set()
    stack = [tdd.root]
    visited: set[int] = set()
    while stack:
        node = stack.pop()
        if node is TERMINAL or isinstance(node, CvLeaf) or id(node) in visited:
            continue
        visited.add(id(node))
        seen.add(node.index)
        stack.append(node.low)
        stack.append(node.high)
    return seen


def canonical_labels(tdd: Tdd) -> Tdd:
    mapping = {label: position for position, label in enumerate(sorted(labels_of(tdd)))}
    return relabel(tdd, mapping) if mapping else tdd


def erase(tdd: Tdd, position: int, tolerance: float = 0.0) -> Tdd | None:
    """Erase a classical label; ``None`` if the tensor depends on it."""
    if tdd.root is TERMINAL:
        return tdd
    if tdd.root.index > position:
        return tdd
    if tdd.root.index == position:
        low = erase(Tdd(tdd.weight * tdd.root.low_weight, tdd.root.low), position, tolerance)
        high = erase(Tdd(tdd.weight * tdd.root.high_weight, tdd.root.high), position, tolerance)
        if low is None or high is None:
            return None
        if not low.same(high, tolerance):
            return None
        return low

    low = erase(Tdd(tdd.weight * tdd.root.low_weight, tdd.root.low), position, tolerance)
    high = erase(Tdd(tdd.weight * tdd.root.high_weight, tdd.root.high), position, tolerance)
    if low is None or high is None:
        return None
    factor, node = DEFAULT_FACTORY.node(
        tdd.root.index, low.weight, low.root, high.weight, high.root
    )
    return Tdd(factor, node)


def q_equivalent(left: Tdd, right: Tdd, outcomes: set[int], tolerance: float = 1e-9) -> bool | None:
    """q-equivalence: erase all observed outcomes and compare the operators.

    Returns ``None`` when an outcome still influences the output.
    """
    left_erased = _erase_all(left, outcomes, tolerance)
    right_erased = _erase_all(right, outcomes, tolerance)
    if left_erased is None or right_erased is None:
        return None
    return canonical_labels(left_erased).same(canonical_labels(right_erased), tolerance)


def _erase_all(tdd: Tdd, outcomes: set[int], tolerance: float) -> Tdd | None:
    current = tdd
    for label in sorted(outcomes):
        if label not in labels_of(current):
            continue
        current = erase(current, label, tolerance)
        if current is None:
            return None
    return current
