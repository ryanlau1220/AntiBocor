"""Typed arithmetic expression language for question families.

Text is parsed with Python's ``ast`` module and accepted only when every node
is whitelisted. Nothing is executed: evaluation walks the typed tree with exact
fractions, and SymPy objects are built directly from the tree.
"""
from __future__ import annotations

import ast
from collections.abc import Mapping
from dataclasses import dataclass
from fractions import Fraction
import re

import sympy as sp

NAME = re.compile(r"[a-z][a-z0-9_]{0,15}")
PLACEHOLDER = re.compile(r"\{([a-z][a-z0-9_]{0,15})\}")
MAX_NODES = 40
MAX_EXPONENT = 4
MAX_CONSTANT = 10_000


class ExpressionError(ValueError):
    """Raised when text is not a valid expression in the family language."""


@dataclass(frozen=True)
class Num:
    value: int


@dataclass(frozen=True)
class Var:
    name: str


@dataclass(frozen=True)
class Neg:
    operand: Expr


@dataclass(frozen=True)
class Bin:
    op: str  # one of + - * / ^
    left: Expr
    right: Expr


Expr = Num | Var | Neg | Bin


@dataclass(frozen=True)
class Relation:
    left: Expr
    right: Expr


_OPS = {ast.Add: "+", ast.Sub: "-", ast.Mult: "*", ast.Div: "/", ast.Pow: "^"}
_PRECEDENCE = {"+": 1, "-": 1, "*": 2, "/": 2, "neg": 3, "^": 4}


def _convert(node: ast.AST, count: list[int]) -> Expr:
    count[0] += 1
    if count[0] > MAX_NODES:
        raise ExpressionError(f"Expressions are limited to {MAX_NODES} terms")
    if isinstance(node, ast.Constant) and type(node.value) is int and 0 <= node.value <= MAX_CONSTANT:
        return Num(node.value)
    if isinstance(node, ast.Name) and NAME.fullmatch(node.id):
        return Var(node.id)
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
        return Neg(_convert(node.operand, count))
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.UAdd):
        return _convert(node.operand, count)
    if isinstance(node, ast.BinOp) and type(node.op) in _OPS:
        op = _OPS[type(node.op)]
        left, right = _convert(node.left, count), _convert(node.right, count)
        if op == "^" and not (isinstance(right, Num) and right.value <= MAX_EXPONENT):
            raise ExpressionError(f"Exponents must be whole numbers from 0 to {MAX_EXPONENT}")
        return Bin(op, left, right)
    raise ExpressionError("Use only whole numbers, lowercase names, + - * / ^ and brackets; write multiplication explicitly, e.g. 3*x")


def parse_expression(text: str) -> Expr:
    if not isinstance(text, str) or not 1 <= len(text.strip()) <= 120:
        raise ExpressionError("An expression must contain 1 to 120 characters")
    if not re.fullmatch(r"[a-z0-9_ ()+\-*/^]+", text):
        raise ExpressionError("Expressions may contain only lowercase names, whole numbers, + - * / ^ and brackets")
    if "**" in text:
        raise ExpressionError("Write powers with ^, e.g. x^2")
    try:
        tree = ast.parse(text.replace("^", "**").strip(), mode="eval")
    except SyntaxError as exc:
        raise ExpressionError("The expression could not be parsed; write multiplication explicitly, e.g. 3*x") from exc
    return _convert(tree.body, [0])


def parse_relation(text: str) -> Relation:
    if not isinstance(text, str) or text.count("=") != 1:
        raise ExpressionError("A relation needs exactly one '='")
    left, right = text.split("=")
    return Relation(parse_expression(left), parse_expression(right))


def names(node: Expr | Relation) -> set[str]:
    if isinstance(node, Relation):
        return names(node.left) | names(node.right)
    if isinstance(node, Var):
        return {node.name}
    if isinstance(node, Neg):
        return names(node.operand)
    if isinstance(node, Bin):
        return names(node.left) | names(node.right)
    return set()


def operations(node: Expr | Relation) -> int:
    """Arithmetic operations (binary operators and negations) on both sides."""
    if isinstance(node, Relation):
        return operations(node.left) + operations(node.right)
    if isinstance(node, Neg):
        return 1 + operations(node.operand)
    if isinstance(node, Bin):
        return 1 + operations(node.left) + operations(node.right)
    return 0


def evaluate(node: Expr, env: Mapping[str, int | Fraction]) -> Fraction:
    """Exact evaluation. Raises ZeroDivisionError or KeyError for invalid input."""
    if isinstance(node, Num):
        return Fraction(node.value)
    if isinstance(node, Var):
        return Fraction(env[node.name])
    if isinstance(node, Neg):
        return -evaluate(node.operand, env)
    left, right = evaluate(node.left, env), evaluate(node.right, env)
    if node.op == "+":
        return left + right
    if node.op == "-":
        return left - right
    if node.op == "*":
        return left * right
    if node.op == "/":
        if right == 0:
            raise ZeroDivisionError("division by zero")
        return left / right
    return left ** int(right)


def to_sympy(node: Expr, mapping: Mapping[str, sp.Expr]) -> sp.Expr:
    """Build SymPy objects directly from the typed tree; no string parsing."""
    if isinstance(node, Num):
        return sp.Integer(node.value)
    if isinstance(node, Var):
        return mapping[node.name]
    if isinstance(node, Neg):
        return -to_sympy(node.operand, mapping)
    left, right = to_sympy(node.left, mapping), to_sympy(node.right, mapping)
    return {"+": lambda: left + right, "-": lambda: left - right, "*": lambda: left * right,
            "/": lambda: left / right, "^": lambda: left ** right}[node.op]()


def canonical(relation: Relation, unknown: str) -> str:
    """Structure of a relation with names replaced in order of first appearance.

    Two families with the same canonical relation are siblings: a leak of one
    reveals the question structure of the other, whatever their wording.
    """
    order: dict[str, str] = {}

    def walk(node: Expr) -> str:
        if isinstance(node, Num):
            return str(node.value)
        if isinstance(node, Var):
            if node.name not in order:
                order[node.name] = "u" if node.name == unknown else f"p{len([k for k in order if k != unknown]) + 1}"
            return order[node.name]
        if isinstance(node, Neg):
            return f"(-{walk(node.operand)})"
        return f"({walk(node.left)}{node.op}{walk(node.right)})"

    return f"{walk(relation.left)}={walk(relation.right)}"


def _number(value: Fraction) -> str:
    return str(value.numerator) if value.denominator == 1 else f"{value.numerator}/{value.denominator}"


def render(node: Expr | Relation, values: Mapping[str, int], unknown: str, style: str) -> str:
    """Render with parameter values substituted and the unknown kept as a symbol.

    ``style`` is ``text`` (plain, used in stems and evidence matching), ``latex``
    (KaTeX in the browser) or ``typst`` (math mode in printed papers).
    """
    if style not in {"text", "latex", "typst"}:
        raise ValueError("Unknown render style")
    if isinstance(node, Relation):
        return f"{render(node.left, values, unknown, style)} = {render(node.right, values, unknown, style)}"

    def precedence(n: Expr) -> int:
        if isinstance(n, Bin):
            return _PRECEDENCE[n.op]
        if isinstance(n, Neg):
            return _PRECEDENCE["neg"]
        return 5

    def is_literal(n: Expr) -> bool:
        return isinstance(n, Num) or (isinstance(n, Var) and n.name != unknown)

    def wrap(n: Expr, needed: bool) -> str:
        inner = walk(n)
        if not needed:
            return inner
        return f"\\left({inner}\\right)" if style == "latex" else f"({inner})"

    def walk(n: Expr) -> str:
        if isinstance(n, Num):
            return str(n.value)
        if isinstance(n, Var):
            return n.name if n.name == unknown else _number(Fraction(values[n.name]))
        if isinstance(n, Neg):
            return f"-{wrap(n.operand, precedence(n.operand) < _PRECEDENCE['neg'])}"
        p = _PRECEDENCE[n.op]
        if n.op == "/" and style == "latex":
            return f"\\frac{{{walk(n.left)}}}{{{walk(n.right)}}}"
        if n.op == "/" and style == "typst":
            return f"({walk(n.left)})/({walk(n.right)})"
        if n.op == "^":
            base = wrap(n.left, precedence(n.left) <= p)
            exponent = walk(n.right)
            if style == "text":
                return base + {"0": "⁰", "1": "¹", "2": "²", "3": "³", "4": "⁴"}[exponent]
            return f"{base}^{{{exponent}}}" if style == "latex" else f"{base}^({exponent})"
        left = wrap(n.left, precedence(n.left) < p)
        right = wrap(n.right, precedence(n.right) < p or (n.op in {"-", "/"} and precedence(n.right) == p))
        if n.op == "*":
            # Juxtapose a number with a symbol or bracket (9x, 3(x + 2)); otherwise show ×.
            implicit = is_literal(n.left) and not is_literal(n.right) and not isinstance(n.right, Neg)
            if implicit:
                return f"{left}{right}"
            return f"{left} \\times {right}" if style == "latex" else f"{left} {'times' if style == 'typst' else '×'} {right}"
        symbol = {"+": "+", "-": "−" if style == "text" else "-", "/": "/"}[n.op]
        return f"{left} {symbol} {right}"

    return walk(node)


def fill(template: str, values: Mapping[str, int]) -> str:
    """Replace {name} placeholders with whole-number values."""
    return PLACEHOLDER.sub(lambda match: str(values[match.group(1)]), template)
