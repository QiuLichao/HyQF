import itertools

from hyqf.frontend.parser import parse_source
from hyqf.semantics.typecheck import TypeChecker
from hyqf.symbolic.rules import DEFAULT_RULES
from hyqf.verifier.circuit import extract_circuit
from hyqf.verifier.matrix import effective_unitary
from hyqf.verifier.tdd_contract import build_network, contract, contract_all

SOURCE = """
qfunc demo(q0: Qubit, q1: Qubit) -> (Qubit, Qubit) {
    let q0 = H(q0);
    let (q0, q1) = CX(q0, q1);
    let q1 = RZ(0.5, q1);
    return (q0, q1);
}
"""


def _build():
    program = parse_source(SOURCE, file="contract.hyqf")
    checked = TypeChecker().check(program)
    circuit = extract_circuit(program.declarations[0], checked.semantic_model, DEFAULT_RULES)
    tensors, inputs, outputs = build_network(circuit)
    return circuit, tensors, inputs, outputs


def test_network_labels_follow_the_segment_model():
    _, tensors, inputs, outputs = _build()

    assert [tensor.labels for tensor in tensors] == [(0, 2), (1, 2, 3, 4), (4, 5)]
    assert inputs == (0, 1)
    assert outputs == (3, 5)


def test_contraction_matches_the_matrix_engine():
    circuit, tensors, inputs, outputs = _build()
    final = contract_all(tensors)
    unitary = effective_unitary(circuit)

    assert final.labels == (0, 1, 3, 5)
    for bits in itertools.product((0, 1), repeat=4):
        assignment = [0] * 6
        for label, bit in zip(final.labels, bits):
            assignment[label] = bit
        value = final.tdd.evaluate(assignment)
        row = (assignment[3] << 1) | assignment[5]
        column = (assignment[0] << 1) | assignment[1]
        assert abs(value - unitary[row][column]) < 1e-12


def test_one_step_contracts_exactly_the_shared_label():
    _, tensors, _, _ = _build()
    merged = contract(tensors[0], tensors[1])

    assert merged.labels == (0, 1, 3, 4)
    assert 2 not in merged.labels


def test_contraction_shrinks_to_a_small_tdd():
    _, tensors, _, _ = _build()
    final = contract_all(tensors)

    assert final.size == 15
