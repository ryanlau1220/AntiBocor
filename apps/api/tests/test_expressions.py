from fractions import Fraction

import pytest

from antibocor.domain.expressions import ExpressionError, canonical, evaluate, fill, names, operations, parse_expression, parse_relation, render


@pytest.mark.parametrize("text", ["__import__('os')", "a.b", "f(x)", "x**2", "x^9", "3x", "lambda: 1", "[1]", "x if y else z", "A + 1", "1e9", "x; y"])
def test_rejects_anything_outside_the_whitelist(text):
    with pytest.raises(ExpressionError):
        parse_expression(text)


def test_exact_evaluation_and_names():
    tree = parse_expression("(u + w)*t/2")
    assert names(tree) == {"u", "w", "t"}
    assert evaluate(tree, {"u": 3, "w": 8, "t": 4}) == Fraction(22)
    assert evaluate(parse_expression("p*(100 - r)/100"), {"p": 30, "r": 15}) == Fraction(51, 2)
    with pytest.raises(ZeroDivisionError):
        evaluate(parse_expression("a/b"), {"a": 1, "b": 0})


def test_relation_needs_one_equals_sign():
    with pytest.raises(ExpressionError):
        parse_relation("a = b = c")
    assert names(parse_relation("a*x + b = c")) == {"a", "x", "b", "c"}


def test_operations_count_operators_and_negations():
    assert operations(parse_relation("a*x + b = c")) == 2
    assert operations(parse_relation("y = r*q^2/p^2")) == 4
    assert operations(parse_relation("r = k*s")) == 1
    assert operations(parse_expression("-x")) == 1


def test_canonical_structure_ignores_names_but_not_shape():
    assert canonical(parse_relation("a*x + b = c"), "x") == canonical(parse_relation("n*y + m = t"), "y")
    assert canonical(parse_relation("a*x + b = c"), "x") != canonical(parse_relation("a*(x + b) = c"), "x")


def test_render_styles_keep_the_unknown_symbolic():
    relation = parse_relation("x/a + b = c")
    values = {"a": 3, "b": 4, "c": 9}
    assert render(relation, values, "x", "text") == "x / 3 + 4 = 9"
    assert render(relation, values, "x", "latex") == "\\frac{x}{3} + 4 = 9"
    assert render(relation, values, "x", "typst") == "(x)/(3) + 4 = 9"
    assert render(parse_relation("a*(x + b) = c"), {"a": 2, "b": 5, "c": 16}, "x", "text") == "2(x + 5) = 16"
    assert fill("RM{p} for {n} pens", {"p": 12, "n": 3}) == "RM12 for 3 pens"
