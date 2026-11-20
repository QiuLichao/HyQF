"""Numeric matrix engine for equivalence checking.

The engine computes the full unitary of a straight-line circuit with
double-precision complex numbers and compares two unitaries up to a global
phase factor using an absolute tolerance.

This is the tolerant counterpart of the symbolic rewrite engine:

* the rewrite engine is *sound but incomplete* -- it proves some identities and
  says nothing about the rest;
* the matrix engine is *complete for the supported gate set up to floating
  point error* -- it decides every pair, but the decision is numeric, so two
  circuits that differ by less than the tolerance are reported as equivalent.

The numeric verdict is therefore never a formal proof.  It is the practical
check used after the rewrite rules fail, and it is documented as such.

The comparison works up to global phase: the reference entry of largest
magnitude is used to derive the phase factor ``c = right / left``; the two
matrices are equal iff ``|c| == 1`` and ``right == c * left`` within tolerance.
"""
from __future__ import annotations

import cmath
import math
from dataclasses import dataclass
from typing import Sequence

from hyqf.symbolic.normalize import Gate
from hyqf.verifier.circuit import Circuit

DEFAULT_TOLERANCE = 1e-8
DEFAULT_MAX_QUBITS = 6

Matrix = tuple[tuple[complex, ...], ...]


class MatrixError(Exception):
    """The circuit cannot be represented by the numeric engine."""


def _rz(theta: float) -> Matrix:
    half = theta / 2.0
    return (
        (cmath.exp(-1j * half), 0j),
        (0j, cmath.exp(1j * half)),
    )


STATIC_MATRICES: dict[str, Matrix] = {
    "H": (
        (1 / math.sqrt(2), 1 / math.sqrt(2)),
        (1 / math.sqrt(2), -1 / math.sqrt(2)),
    ),
    "X": ((0, 1), (1, 0)),
    "Y": ((0, -1j), (1j, 0)),
    "Z": ((1, 0), (0, -1)),
    "S": ((1, 0), (0, 1j)),
    "T": ((1, 0), (0, cmath.exp(1j * math.pi / 4))),
    "CX": (
        (1, 0, 0, 0),
        (0, 1, 0, 0),
        (0, 0, 0, 1),
        (0, 0, 1, 0),
    ),
    "CZ": (
        (1, 0, 0, 0),
        (0, 1, 0, 0),
        (0, 0, 1, 0),
        (0, 0, 0, -1),
    ),
    "SWAP": (
        (1, 0, 0, 0),
        (0, 0, 1, 0),
        (0, 1, 0, 0),
        (0, 0, 0, 1),
    ),
}
"""Matrices for DV gates.

The table is allowed to contain gates that the language has not registered
yet; extraction rejects any name the frontend cannot resolve, so unused
entries are harmless.  Parameterised gates are built on demand.
"""


@dataclass(frozen=True)
class MatrixComparison:
    dimension: int
    phase: complex
    phase_magnitude: float
    phase_angle: float
    max_deviation: float
    worst: tuple[int, int]
    equal: bool
    tolerance: float


def gate_matrix(gate: Gate) -> Matrix:
    if gate.name == "RZ":
        try:
            theta = float(gate.params[0])
        except (IndexError, TypeError, ValueError) as error:
            raise MatrixError("RZ requires one numeric parameter") from error
        matrix = _rz(theta)
    else:
        matrix = STATIC_MATRICES.get(gate.name)
        if matrix is None:
            raise MatrixError(f"gate '{gate.name}' has no numeric matrix")
    expected = 1 << len(gate.wires)
    if len(matrix) != expected:
        raise MatrixError(
            f"gate '{gate.name}' expects {len(gate.wires)} wire(s) but has a "
            f"{len(matrix)}x{len(matrix)} matrix"
        )
    return matrix


def effective_unitary(circuit: Circuit) -> Matrix:
    """Unitary of ``circuit`` with rows ordered by the declared outputs."""
    if sorted(circuit.outputs) != list(range(circuit.lines)):
        raise MatrixError("every input wire must be returned exactly once")
    unitary = _build_unitary(circuit)
    return _permute_rows(unitary, circuit.outputs, circuit.lines)


def _permute_rows(unitary: Matrix, outputs: tuple[int, ...], lines: int) -> Matrix:
    """Reindex rows so that output slot ``k`` reads wire ``outputs[k]``.

    Row ``i`` of the result is the row of the wire basis index obtained by
    placing the ``k``-th bit of ``i`` on wire ``outputs[k]``.
    """
    dimension = 1 << lines
    permutation = []
    for index in range(dimension):
        wire_index = 0
        for slot, wire in enumerate(outputs):
            bit = (index >> (lines - 1 - slot)) & 1
            wire_index |= bit << (lines - 1 - wire)
        permutation.append(wire_index)
    return tuple(unitary[wire_index] for wire_index in permutation)


def compare_unitaries(
    left: Matrix,
    right: Matrix,
    tolerance: float = DEFAULT_TOLERANCE,
) -> MatrixComparison:
    if len(left) != len(right) or any(len(a) != len(b) for a, b in zip(left, right)):
        raise MatrixError("the two unitaries have different dimensions")
    dimension = len(left)

    reference = max(
        ((row, column) for row in range(dimension) for column in range(dimension)),
        key=lambda position: abs(left[position[0]][position[1]]),
    )
    anchor = left[reference[0]][reference[1]]
    if abs(anchor) <= tolerance:
        raise MatrixError("the left unitary is numerically zero")
    phase = right[reference[0]][reference[1]] / anchor

    max_deviation = 0.0
    worst = reference
    for row in range(dimension):
        for column in range(dimension):
            deviation = abs(right[row][column] - phase * left[row][column])
            if deviation > max_deviation:
                max_deviation = deviation
                worst = (row, column)

    return MatrixComparison(
        dimension=dimension,
        phase=phase,
        phase_magnitude=abs(phase),
        phase_angle=cmath.phase(phase),
        max_deviation=max_deviation,
        worst=worst,
        equal=abs(abs(phase) - 1.0) <= tolerance and max_deviation <= tolerance,
        tolerance=tolerance,
    )


def _build_unitary(circuit: Circuit) -> Matrix:
    lines = circuit.lines
    dimension = 1 << lines
    unitary = [
        [1.0 + 0j if row == column else 0j for column in range(dimension)]
        for row in range(dimension)
    ]
    for gate in circuit.gates:
        matrix = gate_matrix(gate)
        for column in range(dimension):
            state = [unitary[row][column] for row in range(dimension)]
            _apply_gate(state, matrix, gate, lines)
            for row in range(dimension):
                unitary[row][column] = state[row]
    return tuple(tuple(row) for row in unitary)


def _apply_gate(state: list[complex], matrix: Matrix, gate: Gate, lines: int) -> None:
    if len(gate.wires) == 1:
        _apply_one(state, matrix, gate.wires[0], lines)
    elif len(gate.wires) == 2:
        _apply_two(state, matrix, gate.wires, lines)
    else:
        raise MatrixError(f"gate '{gate.name}' has unsupported arity {len(gate.wires)}")


def _apply_one(state: list[complex], matrix: Matrix, wire: int, lines: int) -> None:
    mask = 1 << (lines - 1 - wire)
    (m00, m01), (m10, m11) = matrix
    for index in range(len(state)):
        if index & mask:
            continue
        low = state[index]
        high = state[index | mask]
        state[index] = m00 * low + m01 * high
        state[index | mask] = m10 * low + m11 * high


def _apply_two(
    state: list[complex],
    matrix: Matrix,
    wires: tuple[int, ...],
    lines: int,
) -> None:
    mask0 = 1 << (lines - 1 - wires[0])
    mask1 = 1 << (lines - 1 - wires[1])
    for base in range(len(state)):
        if base & mask0 or base & mask1:
            continue
        indices = (base, base | mask1, base | mask0, base | mask0 | mask1)
        values = [state[index] for index in indices]
        for row in range(4):
            total = 0j
            for column in range(4):
                total += matrix[row][column] * values[column]
            state[indices[row]] = total


def format_complex(value: complex, *, precision: int = 6, epsilon: float = 1e-12) -> str:
    real = 0.0 if abs(value.real) < epsilon else value.real
    imaginary = 0.0 if abs(value.imag) < epsilon else value.imag
    return f"{real:.{precision}f}{imaginary:+.{precision}f}j"


def format_matrix(matrix: Matrix, *, limit: int = 8) -> list[str]:
    dimension = len(matrix)
    rows = dimension if dimension <= limit else min(4, dimension)
    columns = dimension if dimension <= limit else min(4, dimension)
    lines = []
    for row in range(rows):
        cells = ", ".join(format_complex(matrix[row][column]) for column in range(columns))
        suffix = ", ..." if columns < dimension else ""
        lines.append(f"[{cells}{suffix}]")
    if rows < dimension:
        lines.append("[...]")
    return lines


def format_gates(gates: Sequence[Gate]) -> str:
    if not gates:
        return "（空）"
    parts = []
    for gate in gates:
        parameters = f"({', '.join(str(value) for value in gate.params)})" if gate.params else ""
        wires = ",".join(str(wire) for wire in gate.wires)
        parts.append(f"{gate.name}{parameters}[{wires}]")
    return "；".join(parts)
