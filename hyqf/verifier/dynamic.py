"""Dynamic programs (measurement + classical control) as TDDs, with CV leaves.

DV layer (unchanged): measurements are rank-3 COPY tensors, branches become
``T = f * F_then + (1 - f) * F_else`` on the outcome indices.

CV layer (new): Gaussian gates (D, R, S, BS) are kept *symbolic* -- they are
recorded as a ``CvSequence`` and attached to the leaves of the contracted TDD.
Different sequences are different leaves and are never merged, so one TDD can
describe several CV branches.  A leaf's meaning is its composed affine
symplectic map ``(S, d)``.

Two programs are equivalent when, for every outcome and qubit assignment, the
DV amplitudes agree up to one global phase and the CV sequences compose to the
same ``(S, d)``.
"""
from __future__ import annotations

import itertools
from dataclasses import dataclass

from hyqf.frontend import ast
from hyqf.semantics.model import SemanticModel
from hyqf.semantics.types import QUBIT, QUMODE
from hyqf.symbolic.expressions import exact_scalar
from hyqf.symbolic.normalize import Gate
from hyqf.verifier.circuit import UnsupportedCircuit
from hyqf.verifier.gaussian import CvOp, CvSequence, same_sequence
from hyqf.verifier.matrix import MatrixError
from hyqf.verifier.tdd import TERMINAL, CvPayloadError, Tdd, build_tensor
from hyqf.verifier.tdd_contract import (
    Tensor,
    contract_all,
    discard_tensor,
    gate_tensor,
    measurement_tensor,
)
from hyqf.verifier.tdd_equiv import labels_of, same_up_to_phase
from hyqf.verifier.tdd_ops import add, apply_payload, has_payload, mul, prepend_payload, relabel, reorder


@dataclass(frozen=True)
class DynamicProgram:
    tensors: tuple[Tensor, ...]
    inputs: tuple[int, ...]
    outputs: tuple[int, ...]
    outcomes: tuple[int, ...]
    wires: int
    modes: int = 0
    cv: CvSequence = CvSequence()


def extract_dynamic(declaration: ast.FuncDecl, model: SemanticModel) -> DynamicProgram:
    qubit_params = [p for p in declaration.params if p.annotation == QUBIT]
    mode_params = [p for p in declaration.params if p.annotation == QUMODE]
    for parameter in declaration.params:
        if parameter.annotation not in {QUBIT, QUMODE}:
            raise UnsupportedCircuit(
                f"parameter '{parameter.name}' is neither a Qubit nor a Qumode"
            )

    wires = len(qubit_params)
    names = {parameter.name: index for index, parameter in enumerate(qubit_params)}
    modes = {parameter.name: index for index, parameter in enumerate(mode_params)}
    environment = {wire: wire for wire in range(wires)}
    bits: dict[str, int] = {}
    outcomes: list[int] = []
    try:
        tensors, next_label, returns, cv = _build_block(
            declaration.body, environment, names, modes, bits, outcomes, wires, model, top=True
        )
    except CvPayloadError as error:
        raise UnsupportedCircuit(str(error)) from error
    if returns is None:
        raise UnsupportedCircuit("the function never returns")
    qubit_outputs, returned_bits = returns
    ordered_outcomes = [bit for bit in returned_bits if bit in outcomes]
    ordered_outcomes += [bit for bit in outcomes if bit not in ordered_outcomes]
    return DynamicProgram(
        tuple(tensors),
        tuple(range(wires)),
        tuple(qubit_outputs),
        tuple(ordered_outcomes),
        wires,
        len(mode_params),
        cv,
    )


# --------------------------------------------------------------------------
# blocks


def _build_block(
    block: ast.Block,
    environment: dict[int, int],
    names: dict[str, int],
    modes: dict[str, int],
    bits: dict[str, int],
    outcomes: list[int],
    next_label: int,
    model: SemanticModel,
    *,
    top: bool = False,
) -> tuple[list[Tensor], int, list[int] | None, CvSequence]:
    tensors: list[Tensor] = []
    cv = CvSequence()
    returns: list[int] | None = None
    for statement in block.statements:
        if returns is not None:
            raise UnsupportedCircuit("statements after 'return' are outside the dynamic subset")

        if isinstance(statement, ast.LetStmt):
            if not isinstance(statement.value, ast.CallExpr):
                raise UnsupportedCircuit("only call initialisers are supported")
            target = _callee(model, statement.value)
            if target == "std::measure_z":
                input_label, bit, output = _measure(
                    statement, names, environment, next_label, bits, outcomes
                )
                tensors.append(measurement_tensor(input_label, output, bit))
                next_label += 2
                continue
            if target in _CV_GATES:
                cv = cv.then(_cv_gate(statement.value, target, model, modes))
                continue
            if target in _CONTROLLED_CV_GATES:
                raise UnsupportedCircuit(
                    "qubit-controlled CV gates (CD/CR) are not supported yet"
                )
            tensor, wire_ids, next_label = _gate(
                statement.value, model, names, environment, next_label
            )
            tensors.append(tensor)
            _bind(statement.pattern, wire_ids, names, environment, _gate_outputs(tensor, wire_ids))
            continue

        if isinstance(statement, ast.IfStmt):
            nested, next_label = _conditional(
                statement, names, modes, environment, bits, outcomes, next_label, model, cv
            )
            cv = CvSequence()
            tensors.extend(nested)
            continue

        if isinstance(statement, ast.ExprStmt):
            call = statement.expression
            if isinstance(call, ast.CallExpr) and _callee(model, call) in {
                "std::discard",
                "source::discard",
            }:
                wire = _wire_of(call.arguments[0], names)
                tensors.append(discard_tensor(environment[wire]))
                for name in [name for name, identifier in names.items() if identifier == wire]:
                    del names[name]
                environment.pop(wire, None)
                continue
            raise UnsupportedCircuit("expression statements are outside the dynamic subset")

        if isinstance(statement, ast.ReturnStmt):
            if not top:
                raise UnsupportedCircuit("'return' inside a branch is outside the dynamic subset")
            returns = _return_labels(statement.value, names, modes, environment, bits)
            continue

        raise UnsupportedCircuit(f"{type(statement).__name__} is outside the dynamic subset")
    return tensors, next_label, returns, cv


def _conditional(
    statement: ast.IfStmt,
    names: dict[str, int],
    modes: dict[str, int],
    environment: dict[int, int],
    bits: dict[str, int],
    outcomes: list[int],
    next_label: int,
    model: SemanticModel,
    prefix: CvSequence,
) -> tuple[list[Tensor], int]:
    true_selector, false_selector = _condition_tensors(statement.condition, bits)

    then_names = dict(names)
    then_env = dict(environment)
    then_start = len(outcomes)
    then_tensors, next_label, _, then_cv = _build_block(
        statement.then_block, then_env, then_names, modes, bits, outcomes, next_label, model
    )
    then_outcomes = outcomes[then_start:]

    else_names = dict(names)
    else_env = dict(environment)
    else_start = len(outcomes)
    if statement.else_block is not None:
        else_tensors, next_label, _, else_cv = _build_block(
            statement.else_block, else_env, else_names, modes, bits, outcomes, next_label, model
        )
        else_outcomes = outcomes[else_start:]
    else:
        else_tensors, else_cv, else_outcomes = [], CvSequence(), []

    for label in else_outcomes:
        if label not in then_outcomes:
            then_tensors.append(_ones(label))
    for label in then_outcomes:
        if label not in else_outcomes:
            else_tensors.append(_ones(label))

    for wire in list(environment):
        in_then = wire in then_env
        in_else = wire in else_env
        if not in_then and not in_else:
            del environment[wire]
            for name in [name for name, identifier in names.items() if identifier == wire]:
                del names[name]
        elif in_then != in_else:
            raise UnsupportedCircuit("a quantum value is discarded on only one branch")

    wires = sorted(
        {
            wire
            for wire, label in {**then_env, **else_env}.items()
            if wire in environment
            and (then_env.get(wire) != environment[wire] or else_env.get(wire) != environment[wire])
        }
    )
    outputs = {wire: next_label + index for index, wire in enumerate(wires)}
    next_label += len(wires)

    then_tensors.extend(_copy(then_env[wire], outputs[wire]) for wire in wires)
    else_tensors.extend(_copy(else_env[wire], outputs[wire]) for wire in wires)

    inputs = {wire: environment[wire] for wire in wires}
    observable = frozenset(list(inputs.values()) + list(outputs.values()) + list(outcomes))
    then_operator = _contract(then_tensors, observable)
    else_operator = _contract(else_tensors, observable)
    if len(then_cv):
        then_operator = Tensor(then_operator.labels, apply_payload(then_operator.tdd, then_cv), then_operator.classical)
    if len(else_cv):
        else_operator = Tensor(else_operator.labels, apply_payload(else_operator.tdd, else_cv), else_operator.classical)
    if len(prefix):
        then_operator = Tensor(then_operator.labels, prepend_payload(then_operator.tdd, prefix), then_operator.classical)
        else_operator = Tensor(else_operator.labels, prepend_payload(else_operator.tdd, prefix), else_operator.classical)
    tensor = _add(_mul(true_selector, then_operator), _mul(false_selector, else_operator))

    for wire, label in outputs.items():
        environment[wire] = label
    for name, wire in {**then_names, **else_names}.items():
        if wire in environment:
            names.setdefault(name, wire)
    return [tensor], next_label


def _contract(tensors: list[Tensor], observable: frozenset[int]) -> Tensor:
    if not tensors:
        return Tensor((), Tdd(1.0, TERMINAL))
    return contract_all(tensors, observable=observable)


def _copy(source: int, target: int) -> Tensor:
    return measurement_tensor(source, target)


def _ones(label: int) -> Tensor:
    tdd = build_tensor((2,), {(0,): 1.0, (1,): 1.0})
    tdd = relabel(tdd, {0: label})
    return Tensor((label,), tdd, frozenset({label}))


def _mul(left: Tensor, right: Tensor) -> Tensor:
    labels = tuple(sorted(set(left.labels) | set(right.labels)))
    return Tensor(labels, mul(left.tdd, right.tdd), left.classical | right.classical)


def _add(left: Tensor, right: Tensor) -> Tensor:
    if left.labels != right.labels:
        raise UnsupportedCircuit("the two branches do not act on the same wires")
    return Tensor(left.labels, add(left.tdd, right.tdd), left.classical | right.classical)


# --------------------------------------------------------------------------
# expressions


_CV_GATES = {"std::D", "std::R", "std::S", "std::BS"}
_CONTROLLED_CV_GATES = {"std::CD", "std::CR", "std::JC"}


def _callee(model: SemanticModel, call: ast.CallExpr) -> str:
    if not isinstance(call.callee, ast.IdentifierExpr):
        raise UnsupportedCircuit("only named calls are supported")
    target = model.call_targets.get(call.node_id)
    if target is None:
        raise UnsupportedCircuit(f"call '{call.callee.name}' has no resolved target")
    return target.qualified_name


def _wire_of(expression: ast.Expr, names: dict[str, int]) -> int:
    if not isinstance(expression, ast.IdentifierExpr) or expression.name not in names:
        raise UnsupportedCircuit("quantum arguments must be tracked wires")
    return names[expression.name]


def _mode_of(expression: ast.Expr, modes: dict[str, int]) -> int:
    if not isinstance(expression, ast.IdentifierExpr) or expression.name not in modes:
        raise UnsupportedCircuit("CV arguments must be tracked modes")
    return modes[expression.name]


def _cv_gate(call: ast.CallExpr, target: str, model: SemanticModel, modes: dict[str, int]) -> CvOp:
    name = target.split("::", 1)[1]
    parameters = []
    mode_ids = []
    for argument in call.arguments:
        if isinstance(argument, ast.IdentifierExpr) and argument.name in modes:
            mode_ids.append(modes[argument.name])
            continue
        value = _numeric(argument)
        if value is None:
            raise UnsupportedCircuit("CV gate arguments must be numbers or modes")
        parameters.append(value)
    return CvOp(name, tuple(parameters), tuple(mode_ids))


def _numeric(expression: ast.Expr) -> complex | None:
    if isinstance(expression, ast.LiteralExpr):
        if expression.literal_kind in {"Int", "Float"}:
            scalar = exact_scalar(expression)
            return None if scalar is None else complex(float(scalar))
        if expression.literal_kind == "Complex":
            return complex(expression.value)
        return None
    if isinstance(expression, ast.UnaryExpr) and expression.operator in {"+", "-"}:
        value = _numeric(expression.operand)
        if value is None:
            return None
        return value if expression.operator == "+" else -value
    return None


def _measure(
    statement: ast.LetStmt,
    names: dict[str, int],
    environment: dict[int, int],
    next_label: int,
    bits: dict[str, int],
    outcomes: list[int],
) -> tuple[int, int, int]:
    if not isinstance(statement.value, ast.CallExpr) or len(statement.value.arguments) != 1:
        raise UnsupportedCircuit("measure_z takes exactly one wire")
    pattern = statement.pattern
    if not isinstance(pattern, ast.TuplePattern) or len(pattern.elements) != 2:
        raise UnsupportedCircuit("measure_z must bind (qubit, bit)")
    qubit_pattern, bit_pattern = pattern.elements
    if not isinstance(qubit_pattern, ast.IdentifierPattern) or not isinstance(
        bit_pattern, ast.IdentifierPattern
    ):
        raise UnsupportedCircuit("measure_z pattern must be two identifiers")
    wire = _wire_of(statement.value.arguments[0], names)
    input_label = environment[wire]
    output = next_label
    bit = next_label + 1
    names[qubit_pattern.name] = wire
    environment[wire] = output
    bits[bit_pattern.name] = bit
    outcomes.append(bit)
    return input_label, bit, output


def _gate(
    call: ast.CallExpr,
    model: SemanticModel,
    names: dict[str, int],
    environment: dict[int, int],
    next_label: int,
) -> tuple[Tensor, tuple[int, ...], int]:
    target = _callee(model, call)
    if not target.startswith("std::"):
        raise UnsupportedCircuit(f"'{target}' has no trusted semantics")
    name = target.split("::", 1)[1]

    parameters = []
    wire_ids = []
    for argument in call.arguments:
        value = exact_scalar(argument)
        if value is not None:
            parameters.append(value)
        else:
            wire_ids.append(_wire_of(argument, names))

    labels = tuple(environment[wire] for wire in wire_ids)
    gate = Gate(name, tuple(parameters), tuple(labels))
    outputs = tuple(next_label + index for index in range(len(wire_ids)))
    try:
        tensor = gate_tensor(gate, labels, outputs)
    except MatrixError as error:
        raise UnsupportedCircuit(f"gate '{name}' has no numeric matrix") from error
    return tensor, tuple(wire_ids), next_label + len(wire_ids)


def _gate_outputs(tensor: Tensor, wire_ids: tuple[int, ...]) -> tuple[int, ...]:
    return tuple(tensor.labels[len(tensor.labels) - len(wire_ids):])


def _bind(
    pattern: ast.Pattern,
    wire_ids: tuple[int, ...],
    names: dict[str, int],
    environment: dict[int, int],
    outputs: tuple[int, ...],
) -> None:
    if isinstance(pattern, ast.IdentifierPattern) and len(wire_ids) == 1:
        names[pattern.name] = wire_ids[0]
        environment[wire_ids[0]] = outputs[0]
        return
    if isinstance(pattern, ast.TuplePattern) and len(pattern.elements) == len(wire_ids):
        for element, wire, output in zip(pattern.elements, wire_ids, outputs):
            if not isinstance(element, ast.IdentifierPattern):
                raise UnsupportedCircuit("only flat identifier patterns are supported")
            names[element.name] = wire
            environment[wire] = output
        return
    raise UnsupportedCircuit("pattern arity does not match the gate result")


def _condition_tensors(expression: ast.Expr, bits: dict[str, int]) -> tuple[Tensor, Tensor]:
    """Build the 0/1 selector tensors of a Boolean condition over outcomes."""
    labels: set[int] = set()
    assignment: dict[int, bool] = {}

    def evaluate(expr: ast.Expr) -> bool:
        if isinstance(expr, ast.LiteralExpr) and expr.literal_kind == "Bool":
            return bool(expr.value)
        if (
            isinstance(expr, ast.CallExpr)
            and isinstance(expr.callee, ast.IdentifierExpr)
            and expr.callee.name == "bool"
            and len(expr.arguments) == 1
        ):
            argument = expr.arguments[0]
            if isinstance(argument, ast.IdentifierExpr) and argument.name in bits:
                label = bits[argument.name]
                labels.add(label)
                return assignment.get(label, False)
            raise UnsupportedCircuit("bool(...) takes a measured result")
        if isinstance(expr, ast.IdentifierExpr) and expr.name in bits:
            label = bits[expr.name]
            labels.add(label)
            return assignment.get(label, False)
        if isinstance(expr, ast.UnaryExpr) and expr.operator == "!":
            return not evaluate(expr.operand)
        if isinstance(expr, ast.BinaryExpr):
            if expr.operator == "&&":
                return evaluate(expr.left) and evaluate(expr.right)
            if expr.operator == "||":
                return evaluate(expr.left) or evaluate(expr.right)
            if expr.operator in ("==", "!="):
                left = evaluate(expr.left)
                right = evaluate(expr.right)
                return (left == right) if expr.operator == "==" else (left != right)
        raise UnsupportedCircuit("condition must be a Boolean expression over measured results")

    evaluate(expression)
    ordered = tuple(sorted(labels))
    true_values: dict[tuple[int, ...], complex] = {}
    false_values: dict[tuple[int, ...], complex] = {}
    for row in itertools.product((0, 1), repeat=len(ordered)):
        assignment = dict(zip(ordered, row))
        if evaluate(expression):
            true_values[row] = 1.0
        else:
            false_values[row] = 1.0

    def build(values: dict[tuple[int, ...], complex]) -> Tensor:
        tdd = build_tensor((2,) * len(ordered), values)
        tdd = relabel(tdd, {position: ordered[position] for position in range(len(ordered))})
        return Tensor(ordered, tdd, frozenset(ordered))

    return build(true_values), build(false_values)


def _return_labels(
    expression: ast.Expr | None,
    names: dict[str, int],
    modes: dict[str, int],
    environment: dict[int, int],
    bits: dict[str, int],
) -> tuple[list[int], list[int]]:
    if expression is None:
        raise UnsupportedCircuit("a unit function has nothing to compare")
    elements = expression.elements if isinstance(expression, ast.TupleExpr) else [expression]
    qubits: list[int] = []
    returned_bits: list[int] = []
    for element in elements:
        if not isinstance(element, ast.IdentifierExpr):
            raise UnsupportedCircuit("return values must be identifiers")
        if element.name in modes:
            continue
        if element.name in names and names[element.name] in environment:
            qubits.append(environment[names[element.name]])
        elif element.name in bits:
            returned_bits.append(bits[element.name])
        else:
            raise UnsupportedCircuit(f"'{element.name}' is not a tracked value")
    return qubits, returned_bits


# --------------------------------------------------------------------------
# comparison


def ensembles_equal(
    left: DynamicProgram,
    right: DynamicProgram,
    tolerance: float = 1e-9,
) -> bool:
    if len(left.outputs) != len(right.outputs) or len(left.outcomes) != len(right.outcomes):
        raise UnsupportedCircuit("the two programs have different interfaces")
    if left.wires != right.wires or left.modes != right.modes:
        raise UnsupportedCircuit("the two programs have different qubit or mode counts")

    try:
        left_tensor = _contract(list(left.tensors), frozenset(left.outcomes))
        right_tensor = _contract(list(right.tensors), frozenset(right.outcomes))
    except CvPayloadError as error:
        raise UnsupportedCircuit(str(error)) from error
    if len(left.cv):
        left_tensor = Tensor(
            left_tensor.labels, apply_payload(left_tensor.tdd, left.cv), left_tensor.classical
        )
    if len(right.cv):
        right_tensor = Tensor(
            right_tensor.labels, apply_payload(right_tensor.tdd, right.cv), right_tensor.classical
        )

    if has_payload(left_tensor.tdd) or has_payload(right_tensor.tdd):
        return _compare_with_payloads(left_tensor, right_tensor, left, right, tolerance)

    try:
        left_order = _canonical_order(left, left_tensor)
        right_order = _canonical_order(right, right_tensor)
        if (
            len(left_order) != len(right_order)
            or len(set(left_order)) != len(left_order)
            or len(set(right_order)) != len(right_order)
        ):
            raise ValueError("the two programs do not share a canonical index order")
        left_canonical = reorder(left_tensor.tdd, left_order)
        right_canonical = reorder(right_tensor.tdd, right_order)
    except ValueError:
        return _compare_values(left_tensor, right_tensor, left, right, tolerance)
    return same_up_to_phase(left_canonical, right_canonical, tolerance)


def canonical_tensor(program: DynamicProgram, tensor: Tensor) -> Tdd:
    """The contracted tensor rebuilt in the role order (inputs, outputs, outcomes)."""
    return reorder(tensor.tdd, _canonical_order(program, tensor))


def _canonical_order(program: DynamicProgram, tensor: Tensor) -> tuple[int, ...]:
    present = labels_of(tensor.tdd)
    order: list[int] = []
    for label in (*program.inputs, *program.outputs, *program.outcomes):
        if label in present and label not in order:
            order.append(label)
    for label in sorted(present):
        if label not in order:
            order.append(label)
    return tuple(order)


def _compare_with_payloads(
    left_tensor: Tensor,
    right_tensor: Tensor,
    left: DynamicProgram,
    right: DynamicProgram,
    tolerance: float,
) -> bool:
    left_order = left.inputs + left.outputs
    right_order = right.inputs + right.outputs
    phase = None
    left_size = _assignment_size(left_tensor, left_order, left.outcomes)
    right_size = _assignment_size(right_tensor, right_order, right.outcomes)
    for outcome_bits in itertools.product((0, 1), repeat=len(left.outcomes)):
        for quantum_bits in itertools.product((0, 1), repeat=len(left_order)):
            left_value, left_payload = _value_and_payload(
                left_tensor.tdd, left_size, left.outcomes, outcome_bits, left_order, quantum_bits
            )
            right_value, right_payload = _value_and_payload(
                right_tensor.tdd, right_size, right.outcomes, outcome_bits, right_order, quantum_bits
            )
            if abs(left_value) <= tolerance and abs(right_value) <= tolerance:
                continue
            if phase is None:
                if abs(left_value) <= tolerance or abs(right_value) <= tolerance:
                    return False
                phase = right_value / left_value
                if abs(abs(phase) - 1.0) > tolerance:
                    return False
            elif abs(right_value - phase * left_value) > tolerance:
                return False
            if not same_sequence(
                left_payload or CvSequence(),
                right_payload or CvSequence(),
                left.modes,
                tolerance,
            ):
                return False
    return True


def _compare_values(
    left_tensor: Tensor,
    right_tensor: Tensor,
    left: DynamicProgram,
    right: DynamicProgram,
    tolerance: float,
) -> bool:
    left_order = left.inputs + left.outputs
    right_order = right.inputs + right.outputs
    phase = None
    left_size = _assignment_size(left_tensor, left_order, left.outcomes)
    right_size = _assignment_size(right_tensor, right_order, right.outcomes)
    for outcome_bits in itertools.product((0, 1), repeat=len(left.outcomes)):
        for quantum_bits in itertools.product((0, 1), repeat=len(left_order)):
            left_value, _ = _value_and_payload(
                left_tensor.tdd, left_size, left.outcomes, outcome_bits, left_order, quantum_bits
            )
            right_value, _ = _value_and_payload(
                right_tensor.tdd, right_size, right.outcomes, outcome_bits, right_order, quantum_bits
            )
            if phase is None:
                if abs(left_value) <= tolerance and abs(right_value) <= tolerance:
                    continue
                if abs(left_value) <= tolerance or abs(right_value) <= tolerance:
                    return False
                phase = right_value / left_value
                if abs(abs(phase) - 1.0) > tolerance:
                    return False
                continue
            if abs(right_value - phase * left_value) > tolerance:
                return False
    return True


def _assignment_size(tensor: Tensor, order: tuple[int, ...], outcomes: tuple[int, ...]) -> int:
    values = [*tensor.labels, *order, *outcomes]
    return max(values) + 1 if values else 1


def _value_and_payload(
    tensor: Tdd,
    size: int,
    outcomes: tuple[int, ...],
    outcome_bits: tuple[int, ...],
    order: tuple[int, ...],
    quantum_bits: tuple[int, ...],
):
    assignment = [0] * size
    for label, bit in zip(outcomes, outcome_bits):
        assignment[label] = bit
    for label, bit in zip(order, quantum_bits):
        assignment[label] = bit
    return tensor.evaluate(assignment), tensor.payload(assignment)
