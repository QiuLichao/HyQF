"""Local rewrite rules for the first symbolic equivalence checker.

The rule set is deliberately tiny and every rule preserves the unitary map
exactly:

``H ; H -> I``            self-inverse gates cancel on the same wires
``X ; X -> I``
``CX ; CX -> I``
``RZ(a) ; RZ(b) -> RZ(a + b)``  additive rotation parameters
``RZ(0) -> I``            zero rotation is the identity

A gate outside this table has no trusted semantics in the initial subset, so
the verifier reports ``Unknown`` instead of guessing.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class GateRule:
    name: str
    parameters: int
    wires: int
    self_inverse: bool = False
    merges_parameters: bool = False
    identity_at_zero: bool = False


DEFAULT_RULES: dict[str, GateRule] = {
    "H": GateRule("H", parameters=0, wires=1, self_inverse=True),
    "X": GateRule("X", parameters=0, wires=1, self_inverse=True),
    "RZ": GateRule(
        "RZ",
        parameters=1,
        wires=1,
        merges_parameters=True,
        identity_at_zero=True,
    ),
    "CX": GateRule("CX", parameters=0, wires=2, self_inverse=True),
}
