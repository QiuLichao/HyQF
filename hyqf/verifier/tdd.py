"""A canonical tensor decision diagram (TDD).

A TDD is a weighted, ordered, reduced binary decision diagram over tensor
indices.  Along any root-to-terminal path, the product of the edge weights
(and the global weight) is one tensor entry; an absent branch means zero.

Canonical form
--------------
Every node is created through :class:`TddFactory`, which enforces:

* one shared ``TERMINAL``;
* a weight convention: the first non-zero edge weight is always ``1`` and the
  common factor is pushed to the parent edge (the root's factor is the global
  weight);
* redundant-node elimination: if both edges lead to the same child with the
  same weight, the index disappears;
* hash-consing: nodes with the same ``(index, children, weights)`` are one
  object.

Given a fixed index order (indices increase along a path), a tensor therefore
has exactly one TDD, so structural equality of two TDD roots is tensor
equality -- the property the equivalence-checking algorithms rely on.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Mapping, Sequence

ZERO = 0j


@dataclass(frozen=True)
class Terminal:
    """The shared terminal node; its value is 1 and it carries no CV payload."""


TERMINAL = Terminal()


@dataclass(frozen=True)
class CvLeaf:
    """A terminal carrying a symbolic Gaussian CV sequence.

    Leaves with different sequences are different objects; they are never
    merged, which is what lets one TDD describe several CV branches.
    """

    sequence: object  # CvSequence; kept untyped to avoid an import cycle

    def label(self) -> str:
        return self.sequence.label()  # type: ignore[attr-defined]


class CvPayloadError(ValueError):
    """Raised when an operation would have to merge two different CV leaves."""


@dataclass(frozen=True)
class TddNode:
    index: int
    low_weight: complex
    low: "TddNode | Terminal"
    high_weight: complex
    high: "TddNode | Terminal"


class TddFactory:
    """Unique table plus weight normalisation for canonical nodes."""

    def __init__(self) -> None:
        self._unique: dict[tuple, TddNode] = {}
        self._leaves: dict[object, CvLeaf] = {}

    def leaf(self, sequence) -> CvLeaf:
        simplify = getattr(sequence, "simplify", None)
        key = simplify() if simplify is not None else sequence
        leaf = self._leaves.get(key)
        if leaf is None:
            leaf = CvLeaf(key)
            self._leaves[key] = leaf
        return leaf

    def node(
        self,
        index: int,
        low_weight: complex,
        low: "TddNode | Terminal",
        high_weight: complex,
        high: "TddNode | Terminal",
    ) -> tuple[complex, "TddNode | Terminal"]:
        """Return ``(factor, node)``; ``factor`` belongs on the incoming edge."""
        if low_weight == 0 and high_weight == 0:
            return ZERO, TERMINAL

        factor = low_weight if low_weight != 0 else high_weight
        normalized_low = low_weight / factor
        normalized_high = high_weight / factor

        if low is high and normalized_low == normalized_high:
            return factor * normalized_low, low

        key = (index, id(low), id(high), normalized_low, normalized_high)
        node = self._unique.get(key)
        if node is None:
            node = TddNode(index, normalized_low, low, normalized_high, high)
            self._unique[key] = node
        return factor, node

    def __len__(self) -> int:
        return len(self._unique)


DEFAULT_FACTORY = TddFactory()


@dataclass(frozen=True)
class Tdd:
    weight: complex
    root: "TddNode | Terminal"

    def evaluate(self, assignment: Sequence[int]) -> complex:
        value = self.weight
        node = self.root
        while isinstance(node, TddNode):
            if assignment[node.index] == 0:
                value *= node.low_weight
                node = node.low
            else:
                value *= node.high_weight
                node = node.high
        return value

    def payload(self, assignment: Sequence[int]):
        """The CV sequence carried by the leaf reached by ``assignment``."""
        node = self.root
        while isinstance(node, TddNode):
            node = node.low if assignment[node.index] == 0 else node.high
        return node.sequence if isinstance(node, CvLeaf) else None

    @property
    def size(self) -> int:
        seen: set[int] = set()

        def visit(node: "TddNode | Terminal | CvLeaf") -> None:
            if node is TERMINAL or id(node) in seen:
                return
            seen.add(id(node))
            if isinstance(node, CvLeaf):
                return
            visit(node.low)
            visit(node.high)

        visit(self.root)
        return len(seen)

    def same(self, other: "Tdd", tolerance: float = 0.0) -> bool:
        """Structural equality; ``tolerance=0`` is exact canonical equality.

        With floating-point weights a small tolerance is usually needed,
        because two computation paths may differ in the last bits.
        """
        if abs(self.weight - other.weight) > tolerance:
            return False
        stack = [(self.root, other.root)]
        while stack:
            left, right = stack.pop()
            if left is TERMINAL or right is TERMINAL:
                if left is not right:
                    return False
                continue
            if isinstance(left, CvLeaf) or isinstance(right, CvLeaf):
                if not (isinstance(left, CvLeaf) and isinstance(right, CvLeaf)):
                    return False
                if left is not right:
                    return False
                continue
            if left.index != right.index:
                return False
            if abs(left.low_weight - right.low_weight) > tolerance:
                return False
            if abs(left.high_weight - right.high_weight) > tolerance:
                return False
            stack.append((left.low, right.low))
            stack.append((left.high, right.high))
        return True


def build_tensor(
    shape: Sequence[int],
    values: Mapping[tuple[int, ...], complex],
    factory: TddFactory | None = None,
) -> Tdd:
    """Build the canonical TDD of a tensor.

    ``values`` maps an index assignment (one non-negative integer per index)
    to its entry; missing assignments are zero.
    """
    factory = factory or DEFAULT_FACTORY

    def go(level: int, prefix: tuple[int, ...]) -> tuple[complex, "TddNode | Terminal"]:
        if level == len(shape):
            return complex(values.get(prefix, 0.0)), TERMINAL
        low_weight, low = go(level + 1, prefix + (0,))
        high_weight, high = go(level + 1, prefix + (1,))
        return factory.node(level, low_weight, low, high_weight, high)

    weight, root = go(0, ())
    return Tdd(weight, root)
