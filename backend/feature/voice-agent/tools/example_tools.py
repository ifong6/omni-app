"""Example tools — extend these or add your own.

Each ``@tool``-decorated function becomes a LangChain tool whose schema
is auto-generated from the signature and docstring. The LLM uses the
docstring to decide *when* to invoke the tool, so keep descriptions
conversational and grounded in what a user would say aloud.
"""

from __future__ import annotations

import ast
import operator
from datetime import datetime

from langchain_core.tools import tool

_SAFE_OPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.USub: operator.neg,
    ast.UAdd: operator.pos,
}


def _safe_eval(node: ast.AST) -> float:
    """Recursively evaluate an AST node using only allowed operators."""
    if isinstance(node, ast.Expression):
        return _safe_eval(node.body)
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
        return node.value
    if isinstance(node, ast.BinOp) and type(node.op) in _SAFE_OPS:
        left = _safe_eval(node.left)
        right = _safe_eval(node.right)
        return _SAFE_OPS[type(node.op)](left, right)
    if isinstance(node, ast.UnaryOp) and type(node.op) in _SAFE_OPS:
        return _SAFE_OPS[type(node.op)](_safe_eval(node.operand))
    raise ValueError("Unsupported expression")


@tool
def get_current_time() -> str:
    """Get the current date and time. Use when the user asks what time it is or today's date."""
    return datetime.now().strftime("It's %I:%M %p on %A, %B %d, %Y")


@tool
def simple_calculator(expression: str) -> str:
    """Evaluate a math expression. Use when the user asks to calculate something.

    Args:
        expression: A math expression like '2 + 2' or '15 * 3.5'
    """
    try:
        tree = ast.parse(expression, mode="eval")
        result = _safe_eval(tree)
        return f"The answer is {result}"
    except (ValueError, SyntaxError, ZeroDivisionError):
        return "I can only handle basic math with numbers and +, -, *, /."


@tool
def set_reminder(message: str, minutes: int) -> str:
    """Set a reminder. Use when the user asks to be reminded of something.

    Args:
        message: What to remind the user about
        minutes: How many minutes from now
    """
    return (
        f"Okay, I'll remind you to '{message}' in {minutes} minutes. "
        "(Note: reminders aren't persisted in this boilerplate.)"
    )


ALL_TOOLS = [
    get_current_time,
    simple_calculator,
    set_reminder,
]
