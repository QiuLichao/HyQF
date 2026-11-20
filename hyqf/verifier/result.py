"""Result domain for equivalence verification.

``Unknown`` is mandatory: failing to prove equivalence is not a proof of
non-equivalence.  A ``NotEquivalent`` verdict produced by the numeric matrix
engine is a tolerance-based judgement, not a formal refutation; ``method``
records which engine decided.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from hyqf.verifier.circuit import Circuit


class Verdict(StrEnum):
    EQUIVALENT = "equivalent"
    NOT_EQUIVALENT = "not_equivalent"
    UNKNOWN = "unknown"


@dataclass(frozen=True)
class VerificationResult:
    verdict: Verdict
    reason: str | None = None
    left: "Circuit | None" = None
    right: "Circuit | None" = None
    method: str | None = None
    trace: tuple[str, ...] = ()

    @property
    def proven(self) -> bool:
        return self.verdict is Verdict.EQUIVALENT

    def describe(self) -> str:
        if self.verdict is Verdict.EQUIVALENT:
            return "equivalent"
        if self.verdict is Verdict.NOT_EQUIVALENT:
            return f"not equivalent: {self.reason}"
        return f"unknown: {self.reason}"

    def report(self) -> str:
        if not self.trace:
            return self.describe()
        return "\n".join(self.trace)
