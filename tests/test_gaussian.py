"""Gaussian CV support: symbolic sequences on TDD leaves."""

import math

from hyqf.frontend.parser import parse_source
from hyqf.semantics.typecheck import TypeChecker
from hyqf.verifier import check_equivalence
from hyqf.verifier.dynamic import _contract, extract_dynamic
from hyqf.verifier.gaussian import CvOp, CvSequence, same_sequence
from hyqf.verifier.tdd_ops import apply_payload
from hyqf.verifier.tdd_dot import to_dot


def op(name, *params, modes=(0,)):
    return CvOp(name, tuple(complex(p) for p in params), tuple(modes))


def sequence(*ops):
    return CvSequence(tuple(ops))


def test_displacements_add():
    assert same_sequence(sequence(op("D", 1.0j), op("D", 2.0j)), sequence(op("D", 3.0j)), 1)


def test_rotations_add():
    assert same_sequence(sequence(op("R", 0.3), op("R", 0.4)), sequence(op("R", 0.7)), 1)


def test_squeezings_add():
    assert same_sequence(sequence(op("S", 0.2), op("S", 0.3)), sequence(op("S", 0.5)), 1)


def test_beamsplitter_is_symplectic():
    bs = CvOp("BS", (complex(0.3), complex(0.7)), (0, 1))
    S, d = sequence(bs).compose(2)
    omega = [[0, 1, 0, 0], [-1, 0, 0, 0], [0, 0, 0, 1], [0, 0, -1, 0]]
    product = [
        [sum(S[i][k] * omega[k][j] for k in range(4)) for j in range(4)] for i in range(4)
    ]
    check = [
        [sum(product[i][k] * S[j][k] for k in range(4)) for j in range(4)] for i in range(4)
    ]
    assert all(abs(check[i][j] - omega[i][j]) < 1e-9 for i in range(4) for j in range(4))
    assert all(abs(value) < 1e-9 for value in d)


D_SUM = """
qfunc left(m: Qumode) -> Qumode {
    let m = D(1.0j, m);
    let m = D(2.0j, m);
    return m;
}
qfunc right(m: Qumode) -> Qumode {
    let m = D(3.0j, m);
    return m;
}
"""


def test_displacement_sum_is_equivalent():
    result = check_equivalence(D_SUM, "left", "right")

    assert result.verdict.value == "equivalent"
    assert result.method == "tdd-ensemble"


CONDITIONAL = """
qfunc left(q: Qubit, m: Qumode) -> (Qubit, Qumode) {
    let q = H(q);
    let (q, c) = measure_z(q);
    if (bool(c)) { let m = D(1.0j, m); }
    return (q, m);
}
qfunc right(q: Qubit, m: Qumode) -> (Qubit, Qumode) {
    let q = H(q);
    let (q, c) = measure_z(q);
    if (bool(c)) { let m = D(1.0j, m); }
    return (q, m);
}
"""


def test_conditional_cv_is_equivalent_to_itself():
    result = check_equivalence(CONDITIONAL, "left", "right")

    assert result.verdict.value == "equivalent"


def test_flipped_condition_is_not_equivalent():
    source = CONDITIONAL.replace("if (bool(c))", "if (!bool(c))", 1)
    result = check_equivalence(source, "left", "right")

    assert result.verdict.value == "not_equivalent"


ORDER_GUARD = """
qfunc left(q: Qubit, m: Qumode) -> (Qubit, Qumode) {
    let (q, c) = measure_z(q);
    if (bool(c)) { let m = D(1.0j, m); }
    let m = R(0.5, m);
    return (q, m);
}
qfunc right(q: Qubit, m: Qumode) -> (Qubit, Qumode) {
    let (q, c) = measure_z(q);
    let m = R(0.5, m);
    if (bool(c)) { let m = D(1.0j, m); }
    return (q, m);
}
"""


def test_cv_order_matters():
    result = check_equivalence(ORDER_GUARD, "left", "right")

    assert result.verdict.value == "not_equivalent"


def test_tdd_leaves_carry_the_cv_sequence():
    program = parse_source(CONDITIONAL, file="x.hyqf")
    checked = TypeChecker().check(program)
    declaration = next(d for d in program.declarations if getattr(d, "name", "") == "left")
    dynamic = extract_dynamic(declaration, checked.semantic_model)
    tensor = _contract(list(dynamic.tensors), frozenset(dynamic.outcomes))
    tdd = apply_payload(tensor.tdd, dynamic.cv) if len(dynamic.cv) else tensor.tdd

    dot = to_dot(tdd, index_labels={0: "q_in", 2: "q_out", 3: "c"})
    assert "D(1j; m0)" in dot
    assert "shape=box" in dot


def _canonical_pair(source: str):
    from hyqf.frontend.parser import parse_source
    from hyqf.semantics.typecheck import TypeChecker
    from hyqf.verifier.dynamic import _canonical_order, _contract, extract_dynamic
    from hyqf.verifier.tdd_ops import apply_payload, reorder_with_payloads

    program = parse_source(source, file="pair.hyqf")
    checked = TypeChecker().check(program)
    declarations = {d.name: d for d in program.declarations if hasattr(d, "name")}
    result = {}
    for side in ("left", "right"):
        dynamic = extract_dynamic(declarations[side], checked.semantic_model)
        final = _contract(list(dynamic.tensors), frozenset(dynamic.outcomes))
        tdd = apply_payload(final.tdd, dynamic.cv) if len(dynamic.cv) else final.tdd
        order = _canonical_order(dynamic, final)
        result[side] = reorder_with_payloads(tdd, order)
    return result["left"], result["right"]


def test_merged_sequences_make_the_two_shapes_identical():
    from hyqf.verifier.tdd_equiv import same_shape

    left, right = _canonical_pair(D_SUM)
    assert same_shape(left, right)


def test_else_and_two_complementary_ifs_share_one_shape():
    from hyqf.verifier.tdd_equiv import same_shape

    left, right = _canonical_pair(
        """
qfunc left(q: Qubit, m: Qumode) -> (Qubit, Qumode) {
    let (q, c) = measure_z(q);
    if (bool(c)) { let m = D(1.0j, m); } else { let m = R(0.5, m); }
    return (q, m);
}
qfunc right(q: Qubit, m: Qumode) -> (Qubit, Qumode) {
    let (q, c) = measure_z(q);
    if (bool(c)) { let m = D(1.0j, m); }
    if (!bool(c)) { let m = R(0.5, m); }
    return (q, m);
}
"""
    )
    assert same_shape(left, right)


def test_simplify_merges_displacements():
    assert sequence(op("D", 1.0j), op("D", 2.0j)).simplify() == sequence(op("D", 3.0j))


def test_simplify_merges_rotations():
    assert sequence(op("R", 0.3), op("R", 0.4)).simplify() == sequence(op("R", 0.7))


def test_simplify_merges_collinear_squeezes():
    assert sequence(op("S", 0.2j), op("S", 0.3j)).simplify() == sequence(op("S", 0.5j))


def test_simplify_keeps_orthogonal_squeezes():
    assert len(sequence(op("S", 0.2j), op("S", 0.3)).simplify()) == 2


def test_simplify_merges_beamsplitters_with_same_phase():
    left = CvOp("BS", (complex(0.15), complex(0.7)), (0, 1))
    right = CvOp("BS", (complex(0.15), complex(0.7)), (0, 1))
    assert CvSequence((left, right)).simplify() == CvSequence((CvOp("BS", (complex(0.3), complex(0.7)), (0, 1)),))


def test_simplify_drops_identities():
    assert len(sequence(op("D", 0j), op("R", 0.0)).simplify()) == 0
