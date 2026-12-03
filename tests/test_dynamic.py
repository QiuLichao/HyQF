"""Dynamic programs: measurement + classical control through TDDs."""

from pathlib import Path

from hyqf.verifier import check_equivalence

EXAMPLES = Path(__file__).resolve().parents[1] / "examples" / "verification"


def _source(name: str) -> str:
    return (EXAMPLES / name).read_text(encoding="utf-8")


def test_deferred_measurement_is_equivalent():
    result = check_equivalence(_source("04_dv_deferred_measurement.hyqf"), "left", "right")

    assert result.verdict.value == "equivalent"
    assert result.method == "tdd-ensemble"


def test_flipped_correction_is_not_equivalent():
    source = _source("04_dv_deferred_measurement.hyqf").replace("bool(c)", "!bool(c)")
    result = check_equivalence(source, "left", "right")

    assert result.verdict.value == "not_equivalent"
    assert result.method == "tdd-ensemble"


def test_measurement_example_reports_a_trace():
    result = check_equivalence(_source("04_dv_deferred_measurement.hyqf"), "left", "right")

    assert any("动态电路" in line for line in result.trace)


MULTI = """
qfunc left(q: Qubit, t: Qubit) -> (Qubit, Qubit) {
    let (q, c) = measure_z(q);
    if (bool(c)) { let t = X(t); let t = X(t); }
    return (q, t);
}
qfunc right(q: Qubit, t: Qubit) -> (Qubit, Qubit) {
    let (q, c) = measure_z(q);
    if (bool(c)) { let t = H(t); let t = H(t); }
    return (q, t);
}
"""

ELSE = """
qfunc left(q: Qubit, t: Qubit) -> (Qubit, Qubit) {
    let (q, c) = measure_z(q);
    if (bool(c)) { let t = X(t); } else { let t = H(t); }
    return (q, t);
}
qfunc right(q: Qubit, t: Qubit) -> (Qubit, Qubit) {
    let (q, c) = measure_z(q);
    if (bool(c)) { let t = X(t); }
    if (!bool(c)) { let t = H(t); }
    return (q, t);
}
"""


def test_a_branch_may_contain_several_gates():
    result = check_equivalence(MULTI, "left", "right")

    assert result.verdict.value == "equivalent"


def test_else_matches_two_complementary_ifs():
    result = check_equivalence(ELSE, "left", "right")

    assert result.verdict.value == "equivalent"
    assert result.method == "tdd-ensemble"


def test_a_different_else_branch_is_not_equivalent():
    source = ELSE.replace("if (!bool(c)) { let t = H(t); }", "if (!bool(c)) { let t = RZ(0.5, t); }")
    result = check_equivalence(source, "left", "right")

    assert result.verdict.value == "not_equivalent"


NESTED_IF = """
qfunc left(q: Qubit, t: Qubit) -> (Qubit, Qubit) {
    let (q, c) = measure_z(q);
    if (bool(c)) { if (bool(c)) { let t = X(t); } }
    return (q, t);
}
qfunc right(q: Qubit, t: Qubit) -> (Qubit, Qubit) {
    let (q, c) = measure_z(q);
    if (bool(c)) { let t = X(t); }
    return (q, t);
}
"""


def test_nested_if_inside_a_branch_is_supported():
    result = check_equivalence(NESTED_IF, "left", "right")

    assert result.verdict.value == "equivalent"
    assert result.method == "tdd-ensemble"


MEASUREMENT_IN_BRANCH = """
qfunc left(q: Qubit, t: Qubit) -> (Qubit, Qubit) {
    let (q, c) = measure_z(q);
    if (bool(c)) { let (t, m) = measure_z(t); }
    return (q, t);
}
qfunc right(q: Qubit, t: Qubit) -> (Qubit, Qubit) {
    let (q, c) = measure_z(q);
    if (bool(c)) { let (t, m) = measure_z(t); }
    return (q, t);
}
"""


def test_measurement_inside_a_branch_is_supported():
    result = check_equivalence(MEASUREMENT_IN_BRANCH, "left", "right")

    assert result.verdict.value == "equivalent"


DISCARD_IN_BRANCH = """
qop discard(q: Qubit) -> Void effects { measurement };

qfunc left(q: Qubit, t: Qubit) -> Qubit {
    let (t, c) = measure_z(t);
    if (bool(c)) { discard(q); } else { discard(q); }
    return t;
}
qfunc right(q: Qubit, t: Qubit) -> Qubit {
    let (t, c) = measure_z(t);
    if (bool(c)) { discard(q); } else { discard(q); }
    return t;
}
"""


def test_discard_inside_a_branch_is_supported():
    result = check_equivalence(DISCARD_IN_BRANCH, "left", "right")

    assert result.verdict.value == "equivalent"


BOOLEAN_ELSE = """
qfunc left(a: Qubit, b: Qubit, t: Qubit) -> (Qubit, Qubit, Qubit) {
    let (a, m0) = measure_z(a);
    let (b, m1) = measure_z(b);
    if (bool(m0) && bool(m1)) { let t = X(t); } else { let t = H(t); }
    return (a, b, t);
}
qfunc right(a: Qubit, b: Qubit, t: Qubit) -> (Qubit, Qubit, Qubit) {
    let (a, m0) = measure_z(a);
    let (b, m1) = measure_z(b);
    if (!(!bool(m0) || !bool(m1))) { let t = X(t); } else { let t = H(t); }
    return (a, b, t);
}
"""


BOOLEAN_PAIR = """
qfunc left(a: Qubit, b: Qubit, t: Qubit) -> (Qubit, Qubit, Qubit) {
    let (a, m0) = measure_z(a);
    let (b, m1) = measure_z(b);
    if (bool(m0) && bool(m1)) { let t = X(t); }
    return (a, b, t);
}
qfunc right(a: Qubit, b: Qubit, t: Qubit) -> (Qubit, Qubit, Qubit) {
    let (a, m0) = measure_z(a);
    let (b, m1) = measure_z(b);
    if (!(!bool(m0) || !bool(m1))) { let t = X(t); }
    return (a, b, t);
}
"""


def test_boolean_condition_with_and_is_supported():
    result = check_equivalence(BOOLEAN_PAIR, "left", "right")

    assert result.verdict.value == "equivalent"
    assert result.method == "tdd-ensemble"


def test_boolean_condition_with_else_is_supported():
    result = check_equivalence(BOOLEAN_ELSE, "left", "right")

    assert result.verdict.value == "equivalent"


def test_boolean_and_versus_or_is_not_equivalent():
    source = BOOLEAN_PAIR.replace(
        "if (!(!bool(m0) || !bool(m1)))",
        "if (bool(m0) || bool(m1))",
    )
    result = check_equivalence(source, "left", "right")

    assert result.verdict.value == "not_equivalent"


def test_canonical_order_makes_both_sides_structurally_equal():
    from hyqf.frontend.parser import parse_source
    from hyqf.semantics.typecheck import TypeChecker
    from hyqf.verifier.dynamic import canonical_tensor, extract_dynamic
    from hyqf.verifier.tdd_contract import contract_all
    from hyqf.verifier.tdd_equiv import same_up_to_phase

    source = _source("04_dv_deferred_measurement.hyqf")
    program = parse_source(source, file="04.hyqf")
    checked = TypeChecker().check(program)
    declarations = {d.name: d for d in program.declarations if hasattr(d, "name")}

    canonical = {}
    for name in ("left", "right"):
        dynamic = extract_dynamic(declarations[name], checked.semantic_model)
        final = contract_all(list(dynamic.tensors), observable=frozenset(dynamic.outcomes))
        canonical[name] = canonical_tensor(dynamic, final)

    assert canonical["left"].size == canonical["right"].size
    assert same_up_to_phase(canonical["left"], canonical["right"], 1e-9)
    assert canonical["left"].root is canonical["right"].root
