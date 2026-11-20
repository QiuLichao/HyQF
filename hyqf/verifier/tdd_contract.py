"""Circuit -> tensor network -> TDD, following the TDD papers.

A straight-line unitary circuit is turned into a tensor network the same way
Hong et al. and Larsen et al. do:

* every gate is a tensor with ``k`` input and ``k`` output indices;
* a wire is a sequence of *segments*: each gate consumes its input segments
  and produces fresh output segments, so an edge is just "two tensors share a
  label";
* the circuit's outer inputs are the initial segments, its outer outputs are
  the final segments in ``Circuit.outputs`` order.

Contraction then repeatedly multiplies two tensors and traces out the labels
they share.  The order is a parameter: the demo uses a simple left-to-right
plan, but the same machinery accepts any plan (this is the knob Larsen et al.
study).
"""
from __future__ import annotations

import itertools
from dataclasses import dataclass

from hyqf.verifier.circuit import Circuit
from hyqf.verifier.matrix import gate_matrix
from hyqf.verifier.tdd import Tdd, build_tensor
from hyqf.verifier.tdd_ops import mul, relabel, sum_out
from hyqf.symbolic.normalize import Gate


@dataclass(frozen=True)
class Tensor:
    labels: tuple[int, ...]
    tdd: Tdd

    @property
    def size(self) -> int:
        return self.tdd.size


def gate_tensor(gate: Gate, input_labels: tuple[int, ...], output_labels: tuple[int, ...]) -> Tensor:
    """One gate as a TDD over its 2k labels, placed in the global index space."""
    matrix = gate_matrix(gate)
    arity = len(gate.wires)
    axes = [(label, "in", slot) for slot, label in enumerate(input_labels)]
    axes += [(label, "out", slot) for slot, label in enumerate(output_labels)]
    axes.sort()

    values = {}
    for bits in itertools.product((0, 1), repeat=2 * arity):
        inputs = [0] * arity
        outputs = [0] * arity
        for slot, (_, kind, index) in enumerate(axes):
            if kind == "in":
                inputs[index] = bits[slot]
            else:
                outputs[index] = bits[slot]
        row = 0
        for bit in outputs:
            row = (row << 1) | bit
        column = 0
        for bit in inputs:
            column = (column << 1) | bit
        values[bits] = complex(matrix[row][column])

    tdd = build_tensor((2,) * (2 * arity), values)
    tdd = relabel(tdd, {position: axes[position][0] for position in range(2 * arity)})
    labels = tuple(sorted(axis[0] for axis in axes))
    return Tensor(labels, tdd)


def build_network(circuit: Circuit) -> tuple[list[Tensor], tuple[int, ...], tuple[int, ...]]:
    """Return (tensors, outer inputs, outer outputs)."""
    next_label = circuit.lines
    current = {wire: wire for wire in range(circuit.lines)}
    tensors: list[Tensor] = []

    for gate in circuit.gates:
        inputs = tuple(current[wire] for wire in gate.wires)
        outputs = []
        for wire in gate.wires:
            outputs.append(next_label)
            next_label += 1
        for wire, label in zip(gate.wires, outputs):
            current[wire] = label
        tensors.append(gate_tensor(gate, inputs, tuple(outputs)))

    outer_outputs = tuple(current[wire] for wire in circuit.outputs)
    return tensors, tuple(range(circuit.lines)), outer_outputs


def contract(left: Tensor, right: Tensor) -> Tensor:
    shared = tuple(sorted(set(left.labels) & set(right.labels)))
    result = mul(left.tdd, right.tdd)
    for position in shared:
        result = sum_out(result, position)
    labels = tuple(sorted((set(left.labels) | set(right.labels)) - set(shared)))
    return Tensor(labels, result)


def contract_all(
    tensors: list[Tensor],
    *,
    steps: list[tuple[int, int, Tensor]] | None = None,
) -> Tensor:
    """Contract everything, always taking the first pair that shares a label."""
    work = list(tensors)
    while len(work) > 1:
        chosen = None
        for i in range(len(work)):
            for j in range(i + 1, len(work)):
                if set(work[i].labels) & set(work[j].labels):
                    chosen = (i, j)
                    break
            if chosen:
                break
        if chosen is None:
            chosen = (0, 1)
        i, j = chosen
        merged = contract(work[i], work[j])
        if steps is not None:
            steps.append((i, j, merged))
        for index in sorted((i, j), reverse=True):
            work.pop(index)
        work.append(merged)
    return work[0]
