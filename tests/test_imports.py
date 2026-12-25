"""Every module imports cleanly as the first import of a fresh interpreter (no circular imports)."""

from __future__ import annotations

import subprocess
import sys

SCRIPT = """
import importlib, pkgutil, sys
import crypto_quant
names = sorted(m.name for m in pkgutil.walk_packages(crypto_quant.__path__, "crypto_quant."))
failed = []
for name in names:
    for loaded in [k for k in sys.modules if k == "crypto_quant" or k.startswith("crypto_quant.")]:
        del sys.modules[loaded]
    try:
        importlib.import_module(name)
    except ImportError as exc:
        failed.append(f"{name}: {exc}")
print(len(names))
print("\\n".join(failed))
"""


def test_each_module_imports_first() -> None:
    cmd = [sys.executable, "-c", SCRIPT]  # fixed script, current interpreter
    out = subprocess.run(cmd, capture_output=True, text=True, check=True).stdout  # ruff: ignore[subprocess-without-shell-equals-true]
    count, *failed = out.strip().splitlines()
    assert int(count) >= 1
    assert failed == []


def test_the_package_stays_light_to_import() -> None:
    heavy = (
        "typer",
        "rich",
        "cupy",
        "crypto_quant.cli",
        "crypto_quant.config.wizard",
        "crypto_quant.models",
        "requests",
    )
    script = f"import sys, crypto_quant; print([name for name in {heavy!r} if name in sys.modules])"
    cmd = [sys.executable, "-c", script]  # fixed script, current interpreter
    out = subprocess.run(cmd, capture_output=True, text=True, check=True).stdout  # ruff: ignore[subprocess-without-shell-equals-true]
    assert out.strip() == "[]"
