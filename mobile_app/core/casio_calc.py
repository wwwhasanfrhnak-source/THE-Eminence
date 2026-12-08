"""CASIO-style Scientific Engineering Calculator Engine.

Supports:
- Modes: DEG, RAD, GRAD
- Memory: M (M+, M-, MR, MC)
- Variables: A, B, C, D, X, Y (Store, Recall)
- Modifiers: SHIFT, ALPHA
- Scientific functions: sin, cos, tan, asin, acos, atan, sinh, cosh, tanh,
  ln, log10, exp, 10^x, x^y, sqrt, x^2, x^-1, factorial (n!), pi, e, Ans.
"""

import math
import re
from dataclasses import dataclass, field


@dataclass
class CasioState:
    mode: str = "DEG"  # DEG, RAD, GRAD
    memory: float = 0.0
    ans: float = 0.0
    variables: dict[str, float] = field(default_factory=lambda: {
        "A": 0.0, "B": 0.0, "C": 0.0, "D": 0.0, "X": 0.0, "Y": 0.0
    })
    shift: bool = False
    alpha: bool = False
    expression: str = ""
    last_result: float | str = 0.0


def to_radians(angle: float, mode: str) -> float:
    mode = mode.upper()
    if mode == "DEG":
        return math.radians(angle)
    elif mode == "GRAD":
        return angle * math.pi / 200.0
    return angle  # RAD


def from_radians(rad: float, mode: str) -> float:
    mode = mode.upper()
    if mode == "DEG":
        return math.degrees(rad)
    elif mode == "GRAD":
        return rad * 200.0 / math.pi
    return rad  # RAD


def factorial(n: float) -> float:
    if n < 0:
        raise ValueError("Factorial of negative number")
    if not n.is_integer():
        return math.gamma(n + 1)
    return float(math.factorial(int(n)))


class CasioEngine:
    def __init__(self):
        self.state = CasioState()

    def set_mode(self, mode: str):
        if mode in ("DEG", "RAD", "GRAD"):
            self.state.mode = mode

    def toggle_shift(self) -> bool:
        self.state.shift = not self.state.shift
        if self.state.shift:
            self.state.alpha = False
        return self.state.shift

    def toggle_alpha(self) -> bool:
        self.state.alpha = not self.state.alpha
        if self.state.alpha:
            self.state.shift = False
        return self.state.alpha

    def memory_clear(self):
        self.state.memory = 0.0

    def memory_add(self, val: float):
        self.state.memory += val

    def memory_sub(self, val: float):
        self.state.memory -= val

    def memory_recall(self) -> float:
        return self.state.memory

    def store_var(self, var_name: str, val: float):
        var_name = var_name.upper()
        if var_name in self.state.variables:
            self.state.variables[var_name] = float(val)

    def recall_var(self, var_name: str) -> float:
        var_name = var_name.upper()
        return self.state.variables.get(var_name, 0.0)

    def evaluate(self, expr: str) -> float:
        expr = str(expr or "").strip()
        if not expr:
            return 0.0

        # Replace constants and variables
        safe_expr = expr
        safe_expr = safe_expr.replace("π", "math.pi").replace("e", "math.e")
        safe_expr = safe_expr.replace("Ans", str(self.state.ans))
        safe_expr = safe_expr.replace("M", str(self.state.memory))
        for var in ("A", "B", "C", "D", "X", "Y"):
            safe_expr = re.sub(rf"\b{var}\b", str(self.state.variables[var]), safe_expr)

        # Replace operators
        safe_expr = safe_expr.replace("^", "**").replace("×", "*").replace("÷", "/")

        # Custom functions for eval environment
        mode = self.state.mode

        def sin_fn(x):
            return math.sin(to_radians(x, mode))

        def cos_fn(x):
            return math.cos(to_radians(x, mode))

        def tan_fn(x):
            return math.tan(to_radians(x, mode))

        def asin_fn(x):
            return from_radians(math.asin(x), mode)

        def acos_fn(x):
            return from_radians(math.acos(x), mode)

        def atan_fn(x):
            return from_radians(math.atan(x), mode)

        def log_fn(x, base=10):
            return math.log10(x) if base == 10 else math.log(x, base)

        env = {
            "math": math,
            "sin": sin_fn,
            "cos": cos_fn,
            "tan": tan_fn,
            "asin": asin_fn,
            "acos": acos_fn,
            "atan": atan_fn,
            "sinh": math.sinh,
            "cosh": math.cosh,
            "tanh": math.tanh,
            "ln": math.log,
            "log": log_fn,
            "sqrt": math.sqrt,
            "fact": factorial,
            "abs": abs,
        }

        # Substitute function names in safe_expr
        # Replace sin(x) -> sin(x), etc.
        try:
            # Evaluate using restricted eval
            result = float(eval(safe_expr, {"__builtins__": None}, env))
            self.state.ans = result
            self.state.last_result = result
            return result
        except Exception as exc:
            raise ValueError(f"خطای محاسباتی: {exc}")
