"""No default hides in the code: a number that stands there is listed here with the reason why it is no setting.

Seen are the assignments outside functions and the defaults of parameters. A number inside a function is not.

Forms that the scan does not see: ``a = a or 5``, ``t.get("retries", 5)`` and ``self.t = 5`` inside a function;
``-1``, ``float("5")``, the arguments of a decorator, ``+=``, and a class inside a function.
"""

from __future__ import annotations

import ast
from collections.abc import Iterator
from pathlib import Path

import pytest

import crypto_quant

ALLOWED = {  # a file, or a file and a name in it
    "_redact.py": "what is searched for secrets, and how much is shown, is never the user's choice",
    "_ui.py: PIPE_WIDTH": "the layout of output that is no terminal; a wider table widens it",
    "config/_machine.py: GIT_TIMEOUT_SECONDS": "decides only whether doctor can answer",
    "config/_machine.py: MIN_FREE_BYTES": "becomes [recorder] min_free_gb with the recorder",
    "config/doctor.py: create_file": "the access rights of a new file",
    "config/schema.py: CLOSE_MATCH": "which name an error message suggests",
    "config/schema.py: SCHEMA": "bounds check a value and give none",
    "models.py: _EPOCH": "the zero of a stamp",
    "models.py: _YEARS": "the years that a stamp can hold",
    "providers/_http.py: _GEO": "status codes of HTTP",
    "providers/_http.py: _MOVED": "status codes of HTTP",
    "providers/_http.py: _PIECE": "bytes read at once; the result does not depend on it",
    "providers/_http.py: _RATE": "status codes of HTTP",
    "providers/_http.py: _REDIRECTS": "a rule of the client, with that of the same host",
    "providers/binance.py: _EPOCH": "the zero of a stamp",
    "providers/binance.py: SPOT_PER_SECOND": "a limit of the venue; the file may only ask for less",
    "providers/binance.py: licences": "the day on which the terms were read",
    "providers/_rows.py: _NAMED": "how many names a warning writes out",
    "providers/binance.py: _WIDEST": "no number of a venue is wider; a wider one would take all the memory",
    "providers/deribit.py: PER_SECOND": "what the plan allows, below the limit of the venue; the file may ask for less",
    "providers/deribit.py: _ROWS": "the most rows that one answer of the venue holds",
    "providers/deribit.py: _WWW_KEEPS": "how long the main host of the venue keeps trades",
    "providers/deribit.py: _BLOCK_DELAY": "how late the venue may publish a block trade",
    "providers/deribit.py: _OI_AGE": "how old the public open interest of the venue is",
    "providers/deribit.py: _EXPIRY_HOUR": "the hour at which the options of the venue expire",
    "providers/deribit.py: _GONE": "status codes of HTTP",
    "providers/deribit.py: _EPOCH": "the zero of a stamp",
    "providers/deribit.py: licences": "the day on which the terms were read",
    "providers/synthetic.py": "the invented world: its seed, dates and prices",
    "special.py": "the numbers of formulas",
    "storage.py: _DELAYS": "0.38 s in all while another program holds a file",
    "testing/data.py": "what the contract suite asks",
}
FUNCTIONS = (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)


def hidden(source: str) -> Iterator[str]:
    """The names whose value holds a number other than 0 and 1."""
    tree = ast.parse(source)
    inside = {node for found in ast.walk(tree) if isinstance(found, FUNCTIONS) for node in ast.walk(found)}
    for node in ast.walk(tree):
        if isinstance(node, FUNCTIONS):
            name, values = getattr(node, "name", "lambda"), [*node.args.defaults, *node.args.kw_defaults]
        elif isinstance(node, ast.Assign | ast.AnnAssign) and node not in inside:
            name = ast.unparse(node.targets[0] if isinstance(node, ast.Assign) else node.target)
            values = [node.value]
        else:
            continue
        held = [part.value for value in values if value for part in ast.walk(value) if isinstance(part, ast.Constant)]
        if any(type(value) in {int, float} and value not in {0, 1} for value in held):
            yield name


def test_every_number_in_the_code_has_a_reason():
    root = Path(crypto_quant.__file__).parent
    found = {
        f"{path.relative_to(root).as_posix()}: {name}"
        for path in root.rglob("*.py")
        for name in hidden(path.read_text(encoding="utf-8"))
    }
    assert sorted(one for one in found if not {one, one.split(": ")[0]} & set(ALLOWED)) == []
    assert sorted(set(ALLOWED) - found - {one.split(": ")[0] for one in found}) == []  # nothing that is gone


@pytest.mark.parametrize(
    "source",
    [
        "x = 5",
        "x: float = -2.5",
        "x = (0, 2)",
        "x = 64 * 1024",
        "x = timedelta(hours=3)",
        "if a:\n    x = 5",
        "class A:\n    x = field(default=5)",
        "def x(a, b=5): ...",
        "class A:\n    def x(self, *, b=(1, 2)): ...",
    ],
)
def test_the_scan_sees_a_number(source):
    assert list(hidden(source)) == ["x"]


@pytest.mark.parametrize("source", ["x = 0", "x = (1, 0.0, True)", "x = '5'", "x: int", "def f(a, b=None): return 5"])
def test_the_scan_leaves_the_rest(source):
    assert list(hidden(source)) == []
