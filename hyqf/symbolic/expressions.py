"""Exact scalar values used by the symbolic rule engine.

Gate parameters must stay exact.  Integer and decimal literals become
``Decimal``; everything else (symbolic parameters, complex literals) is
rejected by the verifier, which returns ``Unknown`` rather than inventing a
numeric value.
"""
from __future__ import annotations

from decimal import Decimal

from hyqf.frontend import ast

ZERO = Decimal(0)


def exact_scalar(expression: ast.Expr) -> Decimal | None:
    """Return the exact value of a literal expression, or ``None``.

    Only integer and decimal literals (optionally signed) are exact enough to
    feed the rewrite rules.
    """
    if isinstance(expression, ast.LiteralExpr):
        if expression.literal_kind == "Int":
            return canonical_decimal(Decimal(expression.value))
        if expression.literal_kind == "Float":
            assert isinstance(expression.value, Decimal)
            return canonical_decimal(expression.value)
        return None
    if isinstance(expression, ast.UnaryExpr) and expression.operator in {"+", "-"}:
        operand = exact_scalar(expression.operand)
        if operand is None:
            return None
        return operand if expression.operator == "+" else canonical_decimal(-operand)
    return None


def canonical_decimal(value: Decimal) -> Decimal:
    """Drop trailing zeros without switching to exponent notation."""
    normalized = value.normalize()
    if normalized.as_tuple().exponent > 0:
        return normalized.quantize(Decimal(1))
    return normalized


def is_zero(value: Decimal) -> bool:
    return value == ZERO
