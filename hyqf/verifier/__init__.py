"""Equivalence verification for HyQF programs."""
from hyqf.verifier.matrix import DEFAULT_MAX_QUBITS, DEFAULT_TOLERANCE
from hyqf.verifier.result import Verdict, VerificationResult
from hyqf.verifier.verify import check_equivalence, check_program

__all__ = [
    "DEFAULT_MAX_QUBITS",
    "DEFAULT_TOLERANCE",
    "Verdict",
    "VerificationResult",
    "check_equivalence",
    "check_program",
]
