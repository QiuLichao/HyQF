"""A minimal canonical tensor decision diagram (TDD).

A TDD is a weighted, ordered, reduced binary decision diagram over tensor
indices.  Along any root-to-terminal path, the product of the edge weights
(and the global weight) is one tensor entry; an absent branch means zero.

This module implements just enough for figure generation and for later
integration with the verifier:

* ``build_tensor`` turns a dense tensor (given as a sparse mapping) into a
  canonical TDD: common factors are pushed to the parent edge, redundant
  nodes are eliminated, and identical nodes are hash-consed;
* ``Tdd.evaluate`` reads one entry back;
* ``Tdd.size`` counts the non-terminal nodes.

Weights are Python ``complex`` for now.  For exact verification this is the
place to swap in an exact scalar type (for example Q(i, sqrt 2)).
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Mapping, Sequence


@dataclass(frozen=True)
class Terminal:
    """The single shared terminal node; its value is 1."""


TERMINAL = Terminal()


@dataclass(frozen=True)
class TddNode:
    index: int
    low_weight: complex
    low: "TddNode | Terminal"
    high_weight: complex
    high: "TddNode | Terminal"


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

    @property
    def size(self) -> int:
        seen: set[int] = set()

        def visit(node: "TddNode | Terminal") -> None:
            if node is TERMINAL or id(node) in seen:
                return
            seen.add(id(node))
            visit(node.low)
            visit(node.high)

        visit(self.root)
        return len(seen)


def build_tensor(shape: Sequence[int], values: Mapping[tuple[int, ...], complex]) -> Tdd:
    """Build the canonical TDD of a tensor.

    ``values`` maps an index assignment (one non-negative integer per index)
    to its entry; missing assignments are zero.
    """
    intern: dict[TddNode, TddNode] = {}

    def intern_node(node: TddNode) -> TddNode:
        return intern.setdefault(node, node)

    order = tuple(range(len(shape)))

    def go(level: int, prefix: tuple[int, ...]) -> tuple[complex, "TddNode | Terminal"]:
        if level == len(order):
            return complex(values.get(prefix, 0.0)), TERMINAL

        index = order[level]
        low_weight, low = go(level + 1, prefix + (0,))
        high_weight, high = go(level + 1, prefix + (1,))

        if low_weight == 0 and high_weight == 0:
            return 0j, TERMINAL

        factor = low_weight if low_weight != 0 else high_weight
        normalized_low = low_weight / factor
        normalized_high = high_weight / factor

        if low == high and normalized_low == normalized_high:
            return factor * normalized_low, low

        return factor, intern_node(TddNode(index, normalized_low, low, normalized_high, high))

    weight, root = go(0, ())
    return Tdd(weight, root)
