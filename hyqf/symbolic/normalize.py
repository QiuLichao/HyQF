"""Canonical normal form for straight-line unitary circuits.

The normal form is reached by three local, exactly meaning-preserving steps:

1. drop gates that are the identity (``RZ(0)``);
2. compose adjacent gates that act on the same wires (self-inverse
   cancellation and additive parameter merging);
3. bubble gates that act on disjoint wires into a canonical order, since
   gates on disjoint wires commute.

Every step preserves the unitary map, so equal normal forms *prove*
equivalence.  Different normal forms prove nothing: the rule set is
intentionally incomplete and the verifier then reports ``Unknown``.
"""
from __future__ import annotations

from dataclasses import dataclass, replace
from decimal import Decimal
from typing import Mapping, Sequence

from hyqf.symbolic.expressions import canonical_decimal, is_zero
from hyqf.symbolic.rules import GateRule


@dataclass(frozen=True)
class Gate:
    """One gate application on numbered wires."""

    name: str
    params: tuple[Decimal, ...]
    wires: tuple[int, ...]


class NormalizationError(Exception):
    """The rewrite engine did not reach a fixed point within its budget."""


def sort_key(gate: Gate) -> tuple:
    return (gate.wires, gate.name, gate.params)


def is_identity(gate: Gate, rules: Mapping[str, GateRule]) -> bool:
    rule = rules.get(gate.name)
    if rule is None or not rule.identity_at_zero:
        return False
    return all(is_zero(value) for value in gate.params)


def disjoint(left: Gate, right: Gate) -> bool:
    return set(left.wires).isdisjoint(right.wires)


def normalize(
    gates: Sequence[Gate],
    rules: Mapping[str, GateRule],
    *,
    budget: int | None = None,
) -> tuple[Gate, ...]:
    """Rewrite ``gates`` until no local rule applies."""
    current = [gate for gate in gates if not is_identity(gate, rules)]
    limit = budget if budget is not None else (len(current) + 1) ** 2 * 4 + 32
    for _ in range(limit):
        simplified = _order_pass(_compose_pass(current, rules))
        if simplified == current:
            return tuple(current)
        current = simplified
    raise NormalizationError("rewrite rules did not reach a fixed point within the budget")


def _compose_pass(
    gates: Sequence[Gate],
    rules: Mapping[str, GateRule],
) -> list[Gate]:
    result: list[Gate] = []
    for gate in gates:
        if result:
            composed = _compose(result[-1], gate, rules)
            if composed is not None:
                result.pop()
                result.extend(composed)
                continue
        result.append(gate)
    return result


def _compose(
    left: Gate,
    right: Gate,
    rules: Mapping[str, GateRule],
) -> tuple[Gate, ...] | None:
    """Return the replacement for two adjacent gates, or ``None``."""
    if left.name != right.name or left.wires != right.wires:
        return None
    rule = rules.get(left.name)
    if rule is None:
        return None
    if rule.self_inverse:
        return () if left.params == right.params else None
    if rule.merges_parameters:
        params = tuple(canonical_decimal(a + b) for a, b in zip(left.params, right.params))
        merged = replace(left, params=params)
        return () if is_identity(merged, rules) else (merged,)
    return None


def _order_pass(gates: Sequence[Gate]) -> list[Gate]:
    """Swap adjacent disjoint gates that are out of canonical order."""
    result = list(gates)
    for index in range(len(result) - 1):
        current, following = result[index], result[index + 1]
        if disjoint(current, following) and sort_key(following) < sort_key(current):
            result[index], result[index + 1] = following, current
    return result
