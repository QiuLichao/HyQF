"""Circuit / dynamic program -> tensor network -> TDD.

A straight-line unitary circuit is turned into a tensor network the same way
Hong et al. and Larsen et al. do:

* every gate is a tensor with ``k`` input and ``k`` output indices;
* a wire is a sequence of *segments*: each gate consumes its input segments
  and produces fresh output segments, so an edge is just "two tensors share a
  label";
* the circuit's outer inputs are the initial segments, its outer outputs are
  the final segments in ``Circuit.outputs`` order.

Measurements follow Hong et al.:

* a measurement whose outcome is *not* observed is the rank-2 COPY tensor
  ``delta_{x,y}`` (i.e. the identity);
* a measurement whose outcome controls later gates is the rank-3 COPY tensor
  ``delta_{c,x,y}``, with the outcome ``c`` as a classical label;
* a classically controlled gate is a rank-3 tensor: ``c = 0`` acts as the
  identity, ``c = 1`` as the gate.

Classical labels are *not* summed automatically: they stay open until every
consumer has been multiplied in (so classical fan-out is handled like a
hyperedge), and are only traced out when internal.  Contraction therefore
sums a shared label only when exactly two tensors still carry it and it is
not observable.
"""
from __future__ import annotations

import itertools
from dataclasses import dataclass

from hyqf.symbolic.normalize import Gate
from hyqf.verifier.circuit import Circuit
from hyqf.verifier.matrix import gate_matrix
from hyqf.verifier.tdd import Tdd, build_tensor
from hyqf.verifier.tdd_ops import mul, relabel, sum_out


@dataclass(frozen=True)
class Tensor:
    labels: tuple[int, ...]
    tdd: Tdd
    classical: frozenset[int] = frozenset()

    @property
    def size(self) -> int:
        return self.tdd.size


def _make_tensor(
    labels: tuple[int, ...],
    values: dict[tuple[int, ...], complex],
    classical: frozenset[int] = frozenset(),
) -> Tensor:
    labels = tuple(sorted(labels))
    tdd = build_tensor((2,) * len(labels), values)
    tdd = relabel(tdd, {position: labels[position] for position in range(len(labels))})
    return Tensor(labels, tdd, classical)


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

    labels = tuple(sorted(axis[0] for axis in axes))
    tdd = build_tensor((2,) * (2 * arity), {bits: values[bits] for bits in values if values[bits]})
    tdd = relabel(tdd, {position: axis[0] for position, axis in enumerate(axes)})
    return Tensor(labels, tdd)


def measurement_tensor(
    input_label: int,
    output_label: int,
    result_label: int | None = None,
) -> Tensor:
    """Measurement as the rank-2 or rank-3 COPY tensor (Hong et al.)."""
    label_set = {input_label, output_label}
    if result_label is not None:
        label_set.add(result_label)
    labels = tuple(sorted(label_set))
    values = {}
    for bits in itertools.product((0, 1), repeat=len(labels)):
        assignment = dict(zip(labels, bits))
        same = assignment[input_label] == assignment[output_label]
        if result_label is not None:
            same = same and assignment[result_label] == assignment[input_label]
        if same:
            values[bits] = 1.0
    classical = frozenset({result_label}) if result_label is not None else frozenset()
    return _make_tensor(labels, values, classical)


def controlled_gate_tensor(
    gate: Gate,
    control_label: int,
    input_labels: tuple[int, ...],
    output_labels: tuple[int, ...],
    negated: bool = False,
) -> Tensor:
    """Classically controlled gate: active when ``c == 1`` (or ``0`` if negated)."""
    matrix = gate_matrix(gate)
    arity = len(gate.wires)
    labels = tuple(sorted((control_label,) + input_labels + output_labels))
    active = 0 if negated else 1
    values = {}
    for bits in itertools.product((0, 1), repeat=len(labels)):
        assignment = dict(zip(labels, bits))
        inputs = [assignment[label] for label in input_labels]
        outputs = [assignment[label] for label in output_labels]
        if assignment[control_label] != active:
            if inputs == outputs:
                values[bits] = 1.0
        else:
            row = 0
            for bit in outputs:
                row = (row << 1) | bit
            column = 0
            for bit in inputs:
                column = (column << 1) | bit
            values[bits] = complex(matrix[row][column])
    return _make_tensor(labels, values, frozenset({control_label}))


def discard_tensor(label: int) -> Tensor:
    """Trace out a wire: a rank-1 tensor of ones summed over the label."""
    return _make_tensor((label,), {(0,): 1.0, (1,): 1.0})


def build_network(circuit: Circuit) -> tuple[list[Tensor], tuple[int, ...], tuple[int, ...]]:
    """Return (tensors, outer inputs, outer outputs) for a unitary circuit."""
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


def contract(left: Tensor, right: Tensor, sum_labels: set[int] | None = None) -> Tensor:
    shared = set(left.labels) & set(right.labels)
    if sum_labels is None:
        sum_labels = shared
    result = mul(left.tdd, right.tdd)
    for position in sorted(sum_labels):
        result = sum_out(result, position)
    labels = tuple(sorted((set(left.labels) | set(right.labels)) - set(sum_labels)))
    classical = (left.classical | right.classical) - set(sum_labels)
    return Tensor(labels, result, classical)


def contract_all(
    tensors: list[Tensor],
    *,
    observable: frozenset[int] = frozenset(),
    steps: list[tuple[int, int, Tensor]] | None = None,
) -> Tensor:
    """Contract everything, summing an internal label once its last edge is merged."""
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
        shared = set(work[i].labels) & set(work[j].labels)
        sum_labels = {
            label
            for label in shared
            if label not in observable
            and sum(1 for tensor in work if label in tensor.labels) == 2
        }
        merged = contract(work[i], work[j], sum_labels)
        if steps is not None:
            steps.append((i, j, merged))
        for index in sorted((i, j), reverse=True):
            work.pop(index)
        work.append(merged)
    return work[0]
