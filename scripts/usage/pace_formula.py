"""A small, typed expression tree for aim changes. No Python expressions run."""
import ast
import re
from decimal import Decimal, DecimalException, localcontext
from functools import lru_cache

METER = {"used_pct", "remaining_pct", "ahead_pp"}
TIME = {"even_pct", "since_reset_h", "until_reset_h", "block_progress",
        "week_progress", "clock_h", "weekday"}
ARITY = {"min": 2, "max": 2, "clamp": 3, "lerp": 3, "abs": 1, "IF": 3, "known": 1}
OPS = {ast.Add: "+", ast.Sub: "-", ast.Mult: "*", ast.Div: "/", ast.USub: "neg",
       ast.UAdd: "pos", ast.Not: "not", ast.And: "and", ast.Or: "or",
       ast.Lt: "<", ast.LtE: "<=", ast.Gt: ">", ast.GtE: ">=", ast.Eq: "==", ast.NotEq: "!="}


def bounded(x):
    if not x.is_finite() or abs(x) > 1000000:
        raise ValueError("Keep each calculation within a million points.")
    return x


@lru_cache(maxsize=256)
def parse(text, base=False):
    if not isinstance(text, str) or not 0 < len(text) <= 512 or not re.fullmatch(r"[A-Za-z0-9_ .()+*/<>=!,-]+", text):
        raise ValueError("Use one expression of up to 512 characters.")
    src = re.sub(r"\bif\b", "IF", text.strip())
    try:
        tree = ast.parse(src, mode="eval")
    except (SyntaxError, RecursionError) as exc:
        raise ValueError("Check the expression near character %s." % (getattr(exc, "offset", 1) or 1))
    names = TIME if base else TIME | METER | {"lower_aim_pct"}
    count = 0

    def build(n, depth=1):
        nonlocal count
        count += 1

        def fail(message):
            raise ValueError("%s (characters %d–%d)" % (message, n.col_offset + 1, n.end_col_offset))
        if count > 128 or depth > 16:
            fail("Simplify this expression.")
        if isinstance(n, ast.Constant):
            token = src[n.col_offset:n.end_col_offset]
            if not re.fullmatch(r"(?:[0-9]+\.?[0-9]*|\.[0-9]+)", token):
                fail("Use decimal numbers.")
            return ("num", bounded(Decimal(token))), False
        if isinstance(n, ast.Name):
            if n.id not in names:
                fail("Unknown value '%s'.%s" % (n.id, " Try even_pct." if n.id == "week" else ""))
            return ("name", n.id), False
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Name):
            op, args = n.func.id, n.args
            if n.keywords or ARITY.get(op) != len(args):
                fail("Check the function name and number of inputs.")
            if op == "known" and not isinstance(args[0], ast.Name):
                fail("Give known an input name.")
        elif isinstance(n, ast.Compare) and len(n.ops) == 1:
            op, args = OPS.get(type(n.ops[0])), [n.left] + n.comparators
        elif isinstance(n, (ast.UnaryOp, ast.BoolOp, ast.BinOp)):
            op = OPS.get(type(n.op))
            args = ([n.operand] if isinstance(n, ast.UnaryOp) else n.values
                    if isinstance(n, ast.BoolOp) else [n.left, n.right])
        else:
            fail("Use arithmetic or a single comparison.")
        if not op:
            fail("Unsupported operation.")
        parts = [build(a, depth+1) for a in args]
        logical = op in ("and", "or", "not")
        for i, (_, boolean) in enumerate(parts):
            if boolean != (logical or (op == "IF" and i == 0)):
                fail("Check which inputs need numbers and which need comparisons.")
        return (op, *(p[0] for p in parts)), logical or op in ("known", "<", ">", "<=", ">=", "==", "!=")

    result, boolean = build(tree.body)
    if boolean:
        raise ValueError("This formula needs a number at the end.")
    return result


def calculate(tree, inputs, low):
    def visit(node):
        op, *args = node
        if op == "num":
            return bounded(+args[0])
        if op == "name":
            val = inputs.get(args[0])
            if val is None:
                raise ValueError("This formula needs a meter reading.")
            return bounded(+Decimal(str(val)))
        if op == "known":
            return inputs.get(args[0][1]) is not None
        if op == "IF":
            return visit(args[1 if visit(args[0]) else 2])
        if op == "and":
            return all(map(visit, args))
        if op == "or":
            return any(map(visit, args))
        a = visit(args[0])
        if op == "not":
            return not a
        if op in ("pos", "neg", "abs"):
            return a if op == "pos" else -a if op == "neg" else abs(a)
        b = visit(args[1])
        if op == "clamp":
            c = visit(args[2])
            if b > c:
                raise ValueError("Put the lower bound first.")
            return max(b, min(a, c))
        if op == "lerp":
            t = visit(args[2])
            if not 0 <= t <= 1:
                raise ValueError("Use a fraction from 0 to 1.")
            return bounded(a + bounded(bounded(b-a)*t))
        if op == "/" and b == 0:
            raise ValueError("This divides by zero.")
        if op in ("+", "-", "*", "/", "min", "max"):
            return bounded({"+": Decimal.__add__, "-": Decimal.__sub__, "*": Decimal.__mul__,
                            "/": Decimal.__truediv__, "min": min, "max": max}[op](a, b))
        return {"<": a < b, "<=": a <= b, ">": a > b, ">=": a >= b, "==": a == b, "!=": a != b}[op]

    with localcontext() as ctx:
        ctx.prec = 28
        try:
            result = visit(tree)
        except DecimalException:
            raise ValueError("The result is outside the calculation range.")
        if not low <= result <= 100:
            raise ValueError("The result must be between %d and 100." % low)
        return float(result)
