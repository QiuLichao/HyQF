from decimal import Decimal

from hyqf.frontend.parser import parse_source
from hyqf.verifier import Verdict, check_equivalence, check_program


CANCEL = """
qfunc twice(q: Qubit) -> Qubit {
    let q = H(q);
    let q = H(q);
    return q;
}

qfunc identity(q: Qubit) -> Qubit {
    return q;
}
"""

MERGE = """
qfunc merged(q: Qubit) -> Qubit {
    let q = RZ(0.25, q);
    let q = RZ(0.25, q);
    return q;
}

qfunc single(q: Qubit) -> Qubit {
    let q = RZ(0.5, q);
    return q;
}
"""

ZERO_ROTATION = """
qfunc noop(q: Qubit) -> Qubit {
    let q = RZ(0.0, q);
    return q;
}

qfunc identity(q: Qubit) -> Qubit {
    return q;
}
"""

COMMUTE = """
qfunc left_order(a: Qubit, b: Qubit) -> (Qubit, Qubit) {
    let a = H(a);
    let b = X(b);
    return (a, b);
}

qfunc right_order(a: Qubit, b: Qubit) -> (Qubit, Qubit) {
    let b = X(b);
    let a = H(a);
    return (a, b);
}
"""

CX_CANCEL = """
qfunc twice(a: Qubit, b: Qubit) -> (Qubit, Qubit) {
    let (a, b) = CX(a, b);
    let (a, b) = CX(a, b);
    return (a, b);
}

qfunc identity(a: Qubit, b: Qubit) -> (Qubit, Qubit) {
    return (a, b);
}
"""

RENAME = """
qfunc swapped(q: Qubit, r: Qubit) -> (Qubit, Qubit) {
    let (q, r) = (r, q);
    return (q, r);
}

qfunc direct(q: Qubit, r: Qubit) -> (Qubit, Qubit) {
    return (r, q);
}
"""

OUTPUT_ORDER = """
qfunc ordered(q: Qubit, r: Qubit) -> (Qubit, Qubit) {
    return (q, r);
}

qfunc flipped(q: Qubit, r: Qubit) -> (Qubit, Qubit) {
    return (r, q);
}
"""

UNPROVEN = """
qfunc hadamard(q: Qubit) -> Qubit {
    let q = H(q);
    return q;
}

qfunc identity(q: Qubit) -> Qubit {
    return q;
}
"""

INCOMPLETE_RULES = """
qfunc conjugated(q: Qubit) -> Qubit {
    let q = H(q);
    let q = X(q);
    let q = H(q);
    return q;
}

qfunc bare(q: Qubit) -> Qubit {
    let q = X(q);
    return q;
}
"""

MEASUREMENT = """
qfunc measured(q: Qubit) -> (Qubit, Bit) {
    let (q, outcome) = measure_z(q);
    return (q, outcome);
}

qfunc measured_too(q: Qubit) -> (Qubit, Bit) {
    let (q, outcome) = measure_z(q);
    return (q, outcome);
}
"""

BRANCH = """
qfunc branchy(q: Qubit, flag: Bool) -> Qubit {
    if (flag) {
        let q = H(q);
    } else {
        let q = X(q);
    }
    return q;
}

qfunc branchy_too(q: Qubit, flag: Bool) -> Qubit {
    if (flag) {
        let q = H(q);
    } else {
        let q = X(q);
    }
    return q;
}
"""

ALLOCATION = """
qfunc prepare(q: Qubit) -> (Qubit, Qubit) {
    let fresh = new Qubit;
    return (q, fresh);
}

qfunc prepare_too(q: Qubit) -> (Qubit, Qubit) {
    let fresh = new Qubit;
    return (q, fresh);
}
"""

CV = """
qfunc displaced(mode: Qumode) -> Qumode {
    let mode = D(1.0j, mode);
    return mode;
}

qfunc displaced_too(mode: Qumode) -> Qumode {
    let mode = D(1.0j, mode);
    return mode;
}
"""

SOURCE_QOP = """
qop G(q: Qubit) -> Qubit effects { unitary };

qfunc applied(q: Qubit) -> Qubit {
    let q = G(q);
    return q;
}

qfunc applied_too(q: Qubit) -> Qubit {
    let q = G(q);
    return q;
}
"""

MISMATCH = """
qfunc one(q: Qubit) -> Qubit {
    return q;
}

qfunc two(a: Qubit, b: Qubit) -> (Qubit, Qubit) {
    return (a, b);
}
"""

ILL_FORMED_QOP = """
qop Prepare() -> Qubit effects { pure };

qfunc uses(q: Qubit) -> Qubit {
    return q;
}
"""


def test_self_inverse_gates_cancel():
    result = check_equivalence(CANCEL, "twice", "identity")

    assert result.verdict is Verdict.EQUIVALENT
    assert result.proven
    assert result.left.gates == ()


def test_rotation_parameters_are_merged_exactly():
    result = check_equivalence(MERGE, "merged", "single")

    assert result.verdict is Verdict.EQUIVALENT
    assert result.left == result.right
    assert result.left.gates[0].params == (Decimal("0.5"),)


def test_zero_rotation_is_the_identity():
    result = check_equivalence(ZERO_ROTATION, "noop", "identity")

    assert result.verdict is Verdict.EQUIVALENT
    assert result.left.gates == ()


def test_disjoint_gates_commute_into_the_same_normal_form():
    result = check_equivalence(COMMUTE, "left_order", "right_order")

    assert result.verdict is Verdict.EQUIVALENT
    assert [gate.name for gate in result.left.gates] == ["H", "X"]


def test_two_qubit_gate_cancels():
    result = check_equivalence(CX_CANCEL, "twice", "identity")

    assert result.verdict is Verdict.EQUIVALENT


def test_tuple_renaming_does_not_change_wire_identity():
    result = check_equivalence(RENAME, "swapped", "direct")

    assert result.verdict is Verdict.EQUIVALENT
    assert result.left.outputs == (1, 0)


def test_different_output_order_is_not_equivalent():
    result = check_equivalence(OUTPUT_ORDER, "ordered", "flipped")

    assert result.verdict is Verdict.NOT_EQUIVALENT
    assert result.method == "matrix"


def test_matrix_engine_refutes_a_non_equivalent_pair():
    result = check_equivalence(UNPROVEN, "hadamard", "identity")

    assert result.verdict is Verdict.NOT_EQUIVALENT
    assert result.method == "matrix"
    assert "not equivalent" in result.describe()


def test_matrix_engine_refutes_conjugation():
    result = check_equivalence(INCOMPLETE_RULES, "conjugated", "bare")

    assert result.verdict is Verdict.NOT_EQUIVALENT
    assert result.method == "matrix"


def test_measurement_is_decided_by_the_dynamic_engine():
    result = check_equivalence(MEASUREMENT, "measured", "measured_too")

    assert result.verdict is Verdict.EQUIVALENT
    assert result.method == "tdd-ensemble"


def test_branch_on_a_bool_parameter_is_outside_the_dynamic_subset():
    result = check_equivalence(BRANCH, "branchy", "branchy_too")

    assert result.verdict is Verdict.UNKNOWN
    assert "Qubit" in result.reason


def test_allocation_is_outside_the_initial_subset():
    result = check_equivalence(ALLOCATION, "prepare", "prepare_too")

    assert result.verdict is Verdict.UNKNOWN
    assert "allocation" in result.reason


def test_cv_values_are_now_handled_by_the_gaussian_engine():
    result = check_equivalence(CV, "displaced", "displaced_too")

    assert result.verdict is Verdict.EQUIVALENT
    assert result.method == "tdd-ensemble"


def test_source_declared_qop_has_no_trusted_semantics():
    result = check_equivalence(SOURCE_QOP, "applied", "applied_too")

    assert result.verdict is Verdict.UNKNOWN
    assert "trusted" in result.reason


def test_mismatched_signatures_are_rejected():
    result = check_equivalence(MISMATCH, "one", "two")

    assert result.verdict is Verdict.UNKNOWN
    assert "identical types" in result.reason


def test_missing_function_is_reported_as_unknown():
    result = check_equivalence(CANCEL, "twice", "absent")

    assert result.verdict is Verdict.UNKNOWN
    assert "absent" in result.reason


def test_frontend_rejection_is_reported_as_unknown():
    result = check_equivalence(ILL_FORMED_QOP, "uses", "uses")

    assert result.verdict is Verdict.UNKNOWN
    assert "frontend rejected" in result.reason


def test_check_program_accepts_an_already_parsed_program():
    program = parse_source(CANCEL, file="cancel.hyqf")
    result = check_program(program, "twice", "identity")

    assert result.verdict is Verdict.EQUIVALENT
