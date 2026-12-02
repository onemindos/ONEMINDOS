# SPDX-License-Identifier: Apache-2.0
"""Bounded decimal arithmetic for the local calculator."""

import ast
from decimal import Decimal, DecimalException, localcontext
import operator
import re

from ...errors import ApiError

EXPRESSION = re.compile(r"[0-9.+*/%() \t-]{1,160}")
BINARY = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
          ast.Div: operator.truediv, ast.Mod: operator.mod}
UNARY = {ast.UAdd: operator.pos, ast.USub: operator.neg}


def evaluate(expression: str) -> str:
    expression = expression.strip()
    try:
        if not EXPRESSION.fullmatch(expression):
            raise ValueError
        tree = ast.parse(expression, mode="eval")
        if sum(1 for _ in ast.walk(tree)) > 64:
            raise ValueError

        def number(node):
            if isinstance(node, ast.Constant) and type(node.value) in (int, float):
                literal = ast.get_source_segment(expression, node)
                return Decimal(literal)
            if isinstance(node, ast.BinOp) and type(node.op) in BINARY:
                return BINARY[type(node.op)](number(node.left), number(node.right))
            if isinstance(node, ast.UnaryOp) and type(node.op) in UNARY:
                return UNARY[type(node.op)](number(node.operand))
            raise ValueError

        with localcontext() as ctx:
            ctx.prec, ctx.Emax, ctx.Emin = 24, 120, -120
            result = +number(tree.body)
            return str(result.normalize()) if result else "0"
    except (SyntaxError, ValueError, DecimalException):
        raise ApiError(422, "conflict", "enter a valid arithmetic expression with a finite result") from None
