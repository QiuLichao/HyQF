"""Symbolic Gaussian CV operations and their phase-space maps.

A CV operation is kept *symbolic*: the leaf of a TDD stores the sequence of
gates, not a truncated Fock tensor.  The semantic content of a sequence is the
affine symplectic map

    x -> S x + d,      x = (q1, p1, ..., qn, pn),

with ``S`` symplectic.  Two sequences are equal iff their composed ``(S, d)``
agree within a tolerance.

Supported gates (Gaussian): D, R, S (one mode), BS (two modes).
Qubit-controlled CV gates (CD, CR) are not handled here.
"""
from __future__ import annotations

import cmath
import math
from dataclasses import dataclass


@dataclass(frozen=True)
class CvOp:
    name: str
    params: tuple[complex, ...]
    modes: tuple[int, ...]

    def label(self) -> str:
        params = ", ".join(_format_parameter(value) for value in self.params)
        modes = ", ".join(f"m{mode}" for mode in self.modes)
        return f"{self.name}({params}; {modes})" if params else f"{self.name}({modes})"


@dataclass(frozen=True)
class CvSequence:
    ops: tuple[CvOp, ...] = ()

    def then(self, op: CvOp) -> "CvSequence":
        return CvSequence(self.ops + (op,))

    def __len__(self) -> int:
        return len(self.ops)

    def label(self) -> str:
        if not self.ops:
            return "I"
        return " · ".join(op.label() for op in self.ops)


    def simplify(self) -> "CvSequence":
        """Merge adjacent compatible gates and drop identities.

        Safe merges (same mode / same two modes):
        * D(a) D(b)  -> D(a+b)
        * R(t1) R(t2) -> R(t1+t2)
        * S(x1) S(x2) -> S(x1+x2) when the parameters are collinear
        * BS(t1, p) BS(t2, p) -> BS(t1+t2, p)
        """
        result: list[CvOp] = []
        for op in self.ops:
            if _is_identity(op):
                continue
            if result:
                merged = _merge(result[-1], op)
                if merged is not None:
                    result.pop()
                    if merged is not None and not _is_identity(merged):
                        result.append(merged)
                    continue
            result.append(op)
        return CvSequence(tuple(result))

    def compose(self, modes: int) -> tuple[list[list[float]], list[float]]:
        """Return the full (2n x 2n, 2n) map of the sequence."""
        size = 2 * modes
        S = [[1.0 if row == column else 0.0 for column in range(size)] for row in range(size)]
        d = [0.0] * size
        for op in self.ops:
            S_op, d_op = _single_map(op, modes)
            S = _matmul(S_op, S)
            d = _shift(S_op, d, d_op)
        return S, d


def _is_identity(op: CvOp) -> bool:
    if op.name in {"D", "R", "S"}:
        return abs(op.params[0]) <= 1e-12
    if op.name == "BS":
        return abs(op.params[0]) <= 1e-12
    return False


def _merge(left: CvOp, right: CvOp) -> CvOp | None:
    if left.name != right.name or left.modes != right.modes:
        return None
    if left.name in {"D", "R"}:
        return CvOp(left.name, (left.params[0] + right.params[0],), left.modes)
    if left.name == "S":
        first, second = left.params[0], right.params[0]
        cross = first.conjugate() * second
        if abs(cross.imag) > 1e-12 * (abs(first) * abs(second) + 1e-300):
            return None
        return CvOp("S", (first + second,), left.modes)
    if left.name == "BS":
        if abs(left.params[1] - right.params[1]) > 1e-12:
            return None
        return CvOp("BS", (left.params[0] + right.params[0], left.params[1]), left.modes)
    return None


def _format_parameter(value: complex) -> str:
    if abs(value.imag) < 1e-12:
        return f"{value.real:g}"
    if abs(value.real) < 1e-12:
        return f"{value.imag:g}j"
    return f"{value.real:g}{value.imag:+g}j"


def _identity(size: int) -> list[list[float]]:
    return [[1.0 if row == column else 0.0 for column in range(size)] for row in range(size)]


def _matmul(a: list[list[float]], b: list[list[float]]) -> list[list[float]]:
    size = len(a)
    return [
        [sum(a[row][k] * b[k][column] for k in range(size)) for column in range(size)]
        for row in range(size)
    ]


def _shift(matrix: list[list[float]], d: list[float], extra: list[float]) -> list[float]:
    size = len(d)
    return [
        sum(matrix[row][column] * d[column] for column in range(size)) + extra[row]
        for row in range(size)
    ]


def _single_map(op: CvOp, modes: int) -> tuple[list[list[float]], list[float]]:
    size = 2 * modes
    S = _identity(size)
    d = [0.0] * size

    if op.name == "D":
        alpha = complex(op.params[0])
        mode = op.modes[0]
        d[2 * mode] = math.sqrt(2.0) * alpha.real
        d[2 * mode + 1] = math.sqrt(2.0) * alpha.imag
        return S, d

    if op.name == "R":
        theta = float(op.params[0].real)
        mode = op.modes[0]
        _put_rotation(S, 2 * mode, theta)
        return S, d

    if op.name == "S":
        xi = complex(op.params[0])
        radius = abs(xi)
        angle = cmath.phase(xi) / 2.0
        mode = op.modes[0]
        _put_squeeze(S, 2 * mode, radius, angle)
        return S, d

    if op.name == "BS":
        theta = float(op.params[0].real)
        phi = float(op.params[1].real)
        first, second = op.modes
        _put_beamsplitter(S, 2 * first, 2 * second, theta, phi)
        return S, d

    raise ValueError(f"unknown CV gate '{op.name}'")


def _put_rotation(S: list[list[float]], offset: int, theta: float) -> None:
    c, s = math.cos(theta), math.sin(theta)
    S[offset][offset] = c
    S[offset][offset + 1] = s
    S[offset + 1][offset] = -s
    S[offset + 1][offset + 1] = c


def _put_squeeze(S: list[list[float]], offset: int, radius: float, angle: float) -> None:
    c, s = math.cos(angle), math.sin(angle)
    rotation = [[c, s], [-s, c]]
    inverse = [[c, -s], [s, c]]
    diagonal = [[math.exp(-radius), 0.0], [0.0, math.exp(radius)]]
    block = _matmul(_matmul(rotation, diagonal), inverse)
    for row in range(2):
        for column in range(2):
            S[offset + row][offset + column] = block[row][column]


def _put_beamsplitter(
    S: list[list[float]], first: int, second: int, theta: float, phi: float
) -> None:
    c, s = math.cos(theta), math.sin(theta)
    cp, sp = math.cos(phi), math.sin(phi)
    # ordering (q1,p1,q2,p2): a1 -> a1 cos t - a2 e^{i phi} sin t
    entries = {
        (first + 0, first + 0): c,
        (first + 0, second + 0): -s * cp,
        (first + 0, second + 1): s * sp,
        (first + 1, first + 1): c,
        (first + 1, second + 0): -s * sp,
        (first + 1, second + 1): -s * cp,
        (second + 0, first + 0): s * cp,
        (second + 0, first + 1): s * sp,
        (second + 0, second + 0): c,
        (second + 1, first + 0): -s * sp,
        (second + 1, first + 1): s * cp,
        (second + 1, second + 1): c,
    }
    for (row, column), value in entries.items():
        S[row][column] = value


def same_sequence(
    left: CvSequence, right: CvSequence, modes: int, tolerance: float = 1e-9
) -> bool:
    S_left, d_left = left.compose(modes)
    S_right, d_right = right.compose(modes)
    return all(
        abs(S_left[row][column] - S_right[row][column]) <= tolerance
        for row in range(2 * modes)
        for column in range(2 * modes)
    ) and all(abs(d_left[index] - d_right[index]) <= tolerance for index in range(2 * modes))
