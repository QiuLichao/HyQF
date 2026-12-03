"""Measurement tensors and q-equivalence, following Hong et al. 2021."""

import pytest

from hyqf.symbolic.normalize import Gate
from hyqf.verifier.tdd_contract import (
    contract,
    controlled_gate_tensor,
    gate_tensor,
    measurement_tensor,
)
from hyqf.verifier.tdd_equiv import canonical_labels, erase, q_equivalent


def test_measurement_plus_controlled_gate_is_the_quantum_controlled_gate():
    # measure q (in 0 -> post 1, outcome 2), then flip t (in 4 -> out 5) when c = 1
    measurement = measurement_tensor(0, 1, 2)
    controlled = controlled_gate_tensor(Gate("X", (), (0,)), 2, (4,), (5,))
    merged = contract(measurement, controlled)

    expected = gate_tensor(Gate("CX", (), (0, 1)), (0, 4), (1, 5))
    assert merged.labels == (0, 1, 4, 5)
    assert merged.tdd.same(expected.tdd, 1e-9)


def test_unobserved_measurement_is_the_identity():
    h = gate_tensor(Gate("H", (), (0,)), (0,), (2,))
    measurement = measurement_tensor(2, 3)
    merged = contract(h, measurement)

    expected = gate_tensor(Gate("H", (), (0,)), (0,), (3,))
    assert canonical_labels(merged.tdd).same(canonical_labels(expected.tdd), 1e-9)


def test_erase_rejects_a_tensor_that_depends_on_the_outcome():
    measurement = measurement_tensor(0, 1, 2)

    assert erase(measurement.tdd, 2) is None


def test_erase_ignores_a_label_the_tensor_does_not_use():
    h = gate_tensor(Gate("H", (), (0,)), (0,), (1,))

    erased = erase(h.tdd, 5)
    assert erased is not None
    assert canonical_labels(erased).same(canonical_labels(h.tdd), 1e-9)


def test_q_equivalence_holds_for_equal_tensors_without_outcome_dependence():
    h = gate_tensor(Gate("H", (), (0,)), (0,), (2,))
    other = gate_tensor(Gate("H", (), (0,)), (0,), (2,))

    assert q_equivalent(h.tdd, other.tdd, {5}) is True


def test_q_equivalence_is_undefined_when_the_outcome_matters():
    measurement = measurement_tensor(0, 1, 2)
    same = measurement_tensor(0, 1, 2)

    assert q_equivalent(measurement.tdd, same.tdd, {2}) is None
