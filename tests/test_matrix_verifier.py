from hyqf.verifier import Verdict, check_equivalence
from hyqf.verifier.matrix import DEFAULT_TOLERANCE


CONJUGATION = """
qfunc conjugated(q: Qubit) -> Qubit {
    let q = X(q);
    let q = RZ(0.3, q);
    let q = X(q);
    return q;
}

qfunc negated(q: Qubit) -> Qubit {
    let q = RZ(-0.3, q);
    return q;
}
"""

CX_REVERSAL = """
qfunc conjugated(a: Qubit, b: Qubit) -> (Qubit, Qubit) {
    let a = H(a);
    let b = H(b);
    let (a, b) = CX(a, b);
    let a = H(a);
    let b = H(b);
    return (a, b);
}

qfunc reversed(a: Qubit, b: Qubit) -> (Qubit, Qubit) {
    let (b, a) = CX(b, a);
    return (a, b);
}
"""

GLOBAL_PHASE = """
qfunc full_turn(q: Qubit) -> Qubit {
    let q = RZ(6.283185307179586, q);
    return q;
}

qfunc identity(q: Qubit) -> Qubit {
    return q;
}
"""

FLIP = """
qfunc flip(q: Qubit) -> Qubit {
    let q = X(q);
    return q;
}

qfunc identity(q: Qubit) -> Qubit {
    return q;
}
"""

ORDER = """
qfunc hx(q: Qubit) -> Qubit {
    let q = H(q);
    let q = X(q);
    return q;
}

qfunc xh(q: Qubit) -> Qubit {
    let q = X(q);
    let q = H(q);
    return q;
}
"""

TINY_ROTATION = """
qfunc tiny(q: Qubit) -> Qubit {
    let q = RZ(0.000000001, q);
    return q;
}

qfunc identity(q: Qubit) -> Qubit {
    return q;
}
"""

SEVEN_QUBITS = """
qfunc seven(a: Qubit, b: Qubit, c: Qubit, d: Qubit, e: Qubit, f: Qubit, g: Qubit)
    -> (Qubit, Qubit, Qubit, Qubit, Qubit, Qubit, Qubit) {
    let a = H(a);
    return (a, b, c, d, e, f, g);
}

qfunc seven_too(a: Qubit, b: Qubit, c: Qubit, d: Qubit, e: Qubit, f: Qubit, g: Qubit)
    -> (Qubit, Qubit, Qubit, Qubit, Qubit, Qubit, Qubit) {
    return (a, b, c, d, e, f, g);
}
"""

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


def test_rotation_conjugation_is_proved_by_matrices():
    result = check_equivalence(CONJUGATION, "conjugated", "negated")

    assert result.verdict is Verdict.EQUIVALENT
    assert result.method == "matrix"
    assert result.reason is None


def test_hadamard_conjugates_the_control_of_cx():
    result = check_equivalence(CX_REVERSAL, "conjugated", "reversed")

    assert result.verdict is Verdict.EQUIVALENT
    assert result.method == "matrix"


def test_global_phase_difference_is_ignored():
    result = check_equivalence(GLOBAL_PHASE, "full_turn", "identity")

    assert result.verdict is Verdict.EQUIVALENT
    assert result.method == "matrix"


def test_different_gates_are_reported_as_not_equivalent():
    result = check_equivalence(FLIP, "flip", "identity")

    assert result.verdict is Verdict.NOT_EQUIVALENT
    assert result.method == "matrix"
    assert "max deviation" in result.reason


def test_reordered_gates_are_not_equivalent():
    result = check_equivalence(ORDER, "hx", "xh")

    assert result.verdict is Verdict.NOT_EQUIVALENT


def test_tolerance_decides_borderline_pairs():
    default = check_equivalence(TINY_ROTATION, "tiny", "identity")
    strict = check_equivalence(TINY_ROTATION, "tiny", "identity", tolerance=1e-12)

    assert default.verdict is Verdict.EQUIVALENT
    assert default.method == "matrix"
    assert strict.verdict is Verdict.NOT_EQUIVALENT


def test_matrix_engine_respects_the_qubit_limit():
    result = check_equivalence(SEVEN_QUBITS, "seven", "seven_too", max_qubits=6)

    assert result.verdict is Verdict.UNKNOWN
    assert "qubit" in result.reason


def test_report_shows_the_intermediate_steps():
    result = check_equivalence(CONJUGATION, "conjugated", "negated")
    report = result.report()

    assert "[2] 预化简" in report
    assert "[3] 正规形不同" in report
    assert "[4] 全局相位" in report
    assert "|c|" in report
    assert "最大偏差" in report
    assert "c × 左" in report
    assert "结论: 在容差内等价" in report


def test_rewrite_engine_still_reports_its_own_method():
    result = check_equivalence(CANCEL, "twice", "identity")

    assert result.verdict is Verdict.EQUIVALENT
    assert result.method == "rewrite"
    assert "重写规则证明" in result.report()


def test_default_tolerance_is_the_documented_value():
    assert DEFAULT_TOLERANCE == 1e-8
