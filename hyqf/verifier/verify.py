"""Equivalence checker for HyQF programs.

The checker follows the v0.1 verification scope in ``HYQF_DESIGN.md``
Section 20.3: two ``qfunc`` declarations with identical types, pure or
unitary effects, a straight-line body, no allocation, no measurement, no
control flow, and no CV values.

Two engines are applied in order:

1. **symbolic rewrite** (``hyqf.symbolic``) -- sound but incomplete; an
   ``Equivalent`` verdict here is an exact proof;
2. **numeric matrices** (``hyqf.verifier.matrix``) -- complete for the
   supported gate set up to floating-point error; it compares the two
   unitaries modulo a global phase within a tolerance and can also report
   ``NotEquivalent``.

Every step appends to ``VerificationResult.trace`` so the decision can be
inspected instead of trusted blindly.
"""
from __future__ import annotations

import math
from dataclasses import replace

from hyqf.diagnostics.errors import DiagnosticError
from hyqf.frontend import ast
from hyqf.frontend.parser import parse_source
from hyqf.semantics.effects import Effect
from hyqf.semantics.typecheck import TypeChecker
from hyqf.semantics.types import QUMODE, VOID
from hyqf.symbolic.normalize import NormalizationError, normalize
from hyqf.symbolic.rules import DEFAULT_RULES
from hyqf.verifier.circuit import Circuit, UnsupportedCircuit, extract_circuit
from hyqf.verifier.dynamic import ensembles_equal, extract_dynamic
from hyqf.verifier.matrix import (
    DEFAULT_MAX_QUBITS,
    DEFAULT_TOLERANCE,
    MatrixError,
    compare_unitaries,
    effective_unitary,
    format_complex,
    format_gates,
    format_matrix,
)
from hyqf.verifier.result import Verdict, VerificationResult


SUPPORTED_EFFECTS = frozenset(
    {
        frozenset({Effect.UNITARY}),
        frozenset({Effect.PURE}),
    }
)


def check_equivalence(
    source: str,
    left: str,
    right: str,
    *,
    file: str = "<verify>",
    tolerance: float = DEFAULT_TOLERANCE,
    max_qubits: int = DEFAULT_MAX_QUBITS,
) -> VerificationResult:
    """Check two ``qfunc`` declarations of one source unit for equivalence."""
    return check_program(
        parse_source(source, file=file),
        left,
        right,
        tolerance=tolerance,
        max_qubits=max_qubits,
    )


def check_program(
    program: ast.Program,
    left: str,
    right: str,
    *,
    tolerance: float = DEFAULT_TOLERANCE,
    max_qubits: int = DEFAULT_MAX_QUBITS,
) -> VerificationResult:
    trace: list[str] = []
    trace.append("[1] 前端检查")

    try:
        checked = TypeChecker().check(program)
    except (DiagnosticError, ValueError) as error:
        return _unknown(trace, f"the frontend rejected the program: {error}")

    declarations = {
        declaration.name: declaration
        for declaration in program.declarations
        if isinstance(declaration, ast.FuncDecl)
    }
    for name in (left, right):
        if name not in declarations:
            return _unknown(trace, f"function '{name}' is not declared")

    left_declaration = declarations[left]
    right_declaration = declarations[right]
    if not (left_declaration.is_quantum and right_declaration.is_quantum):
        return _unknown(trace, "equivalence checking requires two qfunc declarations")
    if _signature(left_declaration) != _signature(right_declaration):
        return _unknown(trace, "the two functions do not have identical types")

    trace.append(f"    函数: {left} / {right}")
    trace.append(f"    类型: {_signature_text(left_declaration)}")
    trace.append(
        f"    效果: {left}={{{_format_effects(checked.effects[left])}}}, "
        f"{right}={{{_format_effects(checked.effects[right])}}}"
    )

    dynamic_effects = frozenset({Effect.MEASUREMENT, Effect.CONTROL})
    has_modes = any(
        parameter.annotation == QUMODE
        for declaration in (left_declaration, right_declaration)
        for parameter in declaration.params
    )
    if has_modes or any(
        dynamic_effects & checked.effects.get(name, frozenset()) for name in (left, right)
    ):
        trace.append("[2] 动态电路: 测量 / 经典控制 → 张量网络 → TDD 逐结果比较")
        try:
            left_dynamic = extract_dynamic(left_declaration, checked.semantic_model)
            right_dynamic = extract_dynamic(right_declaration, checked.semantic_model)
            equal = ensembles_equal(left_dynamic, right_dynamic, tolerance)
        except UnsupportedCircuit as error:
            return _unknown(trace, str(error))
        trace.append(f"    测量结果位数: {len(left_dynamic.outcomes)}")
        trace.append(f"    结论: {'等价' if equal else '不等价'}")
        return VerificationResult(
            Verdict.EQUIVALENT if equal else Verdict.NOT_EQUIVALENT,
            None if equal else "the per-outcome operators differ",
            method="tdd-ensemble",
            trace=tuple(trace),
        )

    for name in (left, right):
        effects = checked.effects.get(name, frozenset())
        if effects not in SUPPORTED_EFFECTS:
            return _unknown(
                trace,
                f"'{name}' has effects {{{_format_effects(effects)}}}; "
                "only pure or unitary functions are in the initial subset",
            )

    try:
        left_circuit = extract_circuit(left_declaration, checked.semantic_model, DEFAULT_RULES)
    except UnsupportedCircuit as error:
        return _unknown(trace, f"'{left}': {error}")
    try:
        right_circuit = extract_circuit(right_declaration, checked.semantic_model, DEFAULT_RULES)
    except UnsupportedCircuit as error:
        return _unknown(trace, f"'{right}': {error}")

    trace.append("[2] 预化简")
    try:
        left_form = _canonical(left_circuit)
        right_form = _canonical(right_circuit)
    except NormalizationError as error:
        return _unknown(trace, str(error))
    for name, original, canonical in (
        (left, left_circuit, left_form),
        (right, right_circuit, right_form),
    ):
        trace.append(f"    {name}: {len(original.gates)} 门 -> {len(canonical.gates)} 门")
        trace.append(f"      化简前: {format_gates(original.gates)}")
        trace.append(f"      化简后: {format_gates(canonical.gates)}")

    if left_form == right_form:
        trace.append("[3] 正规形完全相同")
        trace.append("    结论: equivalent（由重写规则证明）")
        return VerificationResult(
            Verdict.EQUIVALENT, None, left_form, right_form, method="rewrite", trace=tuple(trace)
        )

    trace.append("[3] 正规形不同，转入数值矩阵判定")
    qubits = left_circuit.lines
    if qubits > max_qubits:
        return _unknown(
            trace,
            f"'{left}' and '{right}' need {qubits} qubits, above the matrix limit of {max_qubits}",
        )

    try:
        left_unitary = effective_unitary(left_form)
        right_unitary = effective_unitary(right_form)
        comparison = compare_unitaries(left_unitary, right_unitary, tolerance)
    except MatrixError as error:
        return _unknown(trace, str(error))

    dimension = len(left_unitary)
    trace.append(f"    规模: {dimension}x{dimension}（{qubits} 个量子比特）")
    trace.append(f"    左侧 {left} 的酉矩阵:")
    trace.extend(f"      {line}" for line in format_matrix(left_unitary))
    trace.append(f"    右侧 {right} 的酉矩阵:")
    trace.extend(f"      {line}" for line in format_matrix(right_unitary))

    comparison = compare_unitaries(left_unitary, right_unitary, tolerance)
    trace.append("[4] 全局相位")
    trace.append(f"    c = {format_complex(comparison.phase)}")
    trace.append(f"    |c| = {comparison.phase_magnitude:.12f}（要求与 1 的差不超过容差）")
    trace.append(
        f"    辐角 = {comparison.phase_angle:.12f} rad "
        f"= {math.degrees(comparison.phase_angle):.6f} 度"
    )

    row, column = comparison.worst
    left_value = left_unitary[row][column]
    right_value = right_unitary[row][column]
    trace.append("[5] 逐元素比较")
    trace.append(f"    容差 = {tolerance:.1e}")
    trace.append(f"    最大偏差 = {comparison.max_deviation:.3e}，位置 ({row}, {column})")
    trace.append(f"      左 = {format_complex(left_value)}")
    trace.append(f"      右 = {format_complex(right_value)}")
    trace.append(f"      c × 左 ≈ {format_complex(comparison.phase * left_value)}")

    if comparison.equal:
        trace.append("[6] 结论: 在容差内等价（模全局相位）")
        return VerificationResult(
            Verdict.EQUIVALENT, None, left_form, right_form, method="matrix", trace=tuple(trace)
        )

    reason = (
        f"matrices differ beyond tolerance {tolerance:g}: "
        f"max deviation {comparison.max_deviation:.3e} at ({row}, {column})"
    )
    trace.append("[6] 结论: 超出容差，判为不等价")
    return VerificationResult(
        Verdict.NOT_EQUIVALENT,
        reason,
        left_form,
        right_form,
        method="matrix",
        trace=tuple(trace),
    )


def _canonical(circuit: Circuit) -> Circuit:
    return replace(circuit, gates=normalize(circuit.gates, DEFAULT_RULES))


def _signature(declaration: ast.FuncDecl) -> tuple:
    return (
        tuple(parameter.annotation for parameter in declaration.params),
        declaration.return_type or VOID,
    )


def _signature_text(declaration: ast.FuncDecl) -> str:
    parameters = ", ".join(
        f"{parameter.name}: {parameter.annotation}" for parameter in declaration.params
    )
    returns = declaration.return_type or VOID
    return f"({parameters}) -> {returns}"


def _format_effects(effects) -> str:
    return ", ".join(sorted(effect.value for effect in effects))


def _unknown(trace: list[str], reason: str) -> VerificationResult:
    trace.append("    结果: unknown")
    trace.append(f"    原因: {reason}")
    return VerificationResult(Verdict.UNKNOWN, reason, trace=tuple(trace))
