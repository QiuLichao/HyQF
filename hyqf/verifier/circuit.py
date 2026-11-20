"""Straight-line unitary circuit extracted from a ``qfunc`` body.

The initial verification subset only accepts functions whose quantum values
are plain ``Qubit`` parameters and whose body applies registered unitary gates
to them in straight-line order.  Anything else raises ``UnsupportedCircuit``;
the verifier turns that into an ``Unknown`` verdict with the reason attached.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Mapping

from hyqf.frontend import ast
from hyqf.semantics.model import SemanticModel
from hyqf.semantics.qops import Successor, parameter_quantum_paths
from hyqf.semantics.types import QUBIT
from hyqf.symbolic.expressions import exact_scalar
from hyqf.symbolic.normalize import Gate
from hyqf.symbolic.rules import GateRule


class UnsupportedCircuit(Exception):
    """The function lies outside the initial straight-line unitary subset."""


@dataclass(frozen=True)
class Circuit:
    """Gates on numbered wires plus the wires returned in order."""

    lines: int
    gates: tuple[Gate, ...]
    outputs: tuple[int, ...]


def extract_circuit(
    declaration: ast.FuncDecl,
    model: SemanticModel,
    rules: Mapping[str, GateRule],
) -> Circuit:
    environment: dict[str, int] = {}
    for index, parameter in enumerate(declaration.params):
        if parameter.annotation != QUBIT:
            raise UnsupportedCircuit(
                f"parameter '{parameter.name}' is not a Qubit; the initial subset is DV-only"
            )
        environment[parameter.name] = index

    gates: list[Gate] = []
    outputs: tuple[int, ...] | None = None
    for statement in declaration.body.statements:
        if outputs is not None:
            raise UnsupportedCircuit("statements after 'return' are outside the initial subset")
        if isinstance(statement, ast.LetStmt):
            gates.extend(_lower_let(statement, environment, model, rules))
        elif isinstance(statement, ast.ReturnStmt):
            outputs = _lower_return(statement, environment)
        else:
            raise UnsupportedCircuit(
                f"{type(statement).__name__} is outside the initial straight-line subset"
            )

    if outputs is None:
        raise UnsupportedCircuit("the function never returns a value")
    return Circuit(len(declaration.params), tuple(gates), outputs)


def _lower_let(
    statement: ast.LetStmt,
    environment: dict[str, int],
    model: SemanticModel,
    rules: Mapping[str, GateRule],
) -> list[Gate]:
    value = statement.value
    if isinstance(value, ast.CallExpr):
        gate, output_lines = _lower_call(value, environment, model, rules)
        _bind_pattern(statement.pattern, output_lines, environment)
        return [gate]
    if isinstance(value, ast.TupleExpr):
        lines = tuple(_wire_of(element, environment) for element in value.elements)
        _bind_pattern(statement.pattern, lines, environment)
        return []
    raise UnsupportedCircuit(
        f"'{type(value).__name__}' is outside the initial straight-line subset"
    )


def _lower_call(
    call: ast.CallExpr,
    environment: dict[str, int],
    model: SemanticModel,
    rules: Mapping[str, GateRule],
) -> tuple[Gate, tuple[int, ...]]:
    if not isinstance(call.callee, ast.IdentifierExpr):
        raise UnsupportedCircuit("only named qop calls are supported")
    callable_id = model.call_targets.get(call.node_id)
    if callable_id is None:
        raise UnsupportedCircuit(f"call to '{call.callee.name}' has no resolved target")
    qualified = callable_id.qualified_name
    if not qualified.startswith("std::"):
        raise UnsupportedCircuit(
            f"'{qualified}' has no trusted unitary semantics in the initial subset"
        )
    name = qualified.split("::", 1)[1]
    rule = rules.get(name)
    if rule is None:
        raise UnsupportedCircuit(f"gate '{name}' is not in the rewrite registry")
    signature = model.callable_signatures.get(callable_id)
    if signature is None:
        raise UnsupportedCircuit(f"'{qualified}' has no registered signature")

    quantum_arguments = {
        path.parts[0] for path in parameter_quantum_paths(signature.params)
    }
    classical_arguments = [
        index for index in range(len(call.arguments)) if index not in quantum_arguments
    ]
    if len(quantum_arguments) != rule.wires or len(classical_arguments) != rule.parameters:
        raise UnsupportedCircuit(
            f"gate '{name}' does not match the rewrite registry arity"
        )

    argument_lines: dict[int, int] = {}
    for index in sorted(quantum_arguments):
        argument_lines[index] = _wire_of(call.arguments[index], environment)

    params = []
    for index in classical_arguments:
        value = exact_scalar(call.arguments[index])
        if value is None:
            raise UnsupportedCircuit(
                f"gate '{name}' parameter {index} is not an exact literal"
            )
        params.append(value)

    contract = signature.resource_flow
    if contract is None:
        raise UnsupportedCircuit(f"'{qualified}' has no resource-flow contract")
    output_lines = []
    for _, origin in contract.quantum_outputs:
        if not isinstance(origin, Successor):
            raise UnsupportedCircuit(
                f"'{qualified}' allocates quantum resources, which the initial subset rejects"
            )
        output_lines.append(argument_lines[origin.input_path.parts[0]])

    wires = tuple(argument_lines[index] for index in sorted(quantum_arguments))
    gate = Gate(name, tuple(params), wires)
    return gate, tuple(output_lines)


def _wire_of(expression: ast.Expr, environment: Mapping[str, int]) -> int:
    if not isinstance(expression, ast.IdentifierExpr):
        raise UnsupportedCircuit("quantum arguments must be named wires")
    line = environment.get(expression.name)
    if line is None:
        raise UnsupportedCircuit(f"'{expression.name}' is not a tracked quantum wire")
    return line


def _bind_pattern(
    pattern: ast.Pattern,
    lines: tuple[int, ...],
    environment: dict[str, int],
) -> None:
    if isinstance(pattern, ast.IdentifierPattern):
        if len(lines) != 1:
            raise UnsupportedCircuit("let pattern arity does not match the result")
        environment[pattern.name] = lines[0]
        return
    if isinstance(pattern, ast.TuplePattern):
        if len(pattern.elements) != len(lines):
            raise UnsupportedCircuit("tuple pattern arity does not match the result")
        for element, line in zip(pattern.elements, lines):
            if not isinstance(element, ast.IdentifierPattern):
                raise UnsupportedCircuit("only flat identifier patterns are supported")
            environment[element.name] = line
        return
    raise UnsupportedCircuit("only identifier and tuple patterns are supported")


def _lower_return(
    statement: ast.ReturnStmt,
    environment: Mapping[str, int],
) -> tuple[int, ...]:
    if statement.value is None:
        raise UnsupportedCircuit("a unit qfunc has no unitary map to compare")
    if isinstance(statement.value, ast.TupleExpr):
        return tuple(_wire_of(element, environment) for element in statement.value.elements)
    return (_wire_of(statement.value, environment),)
