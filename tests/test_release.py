"""Release packaging: single-source version and private files kept out of git."""

from __future__ import annotations

import importlib.metadata
import subprocess
from pathlib import Path

import pytest

import crypto_quant

ROOT = Path(__file__).resolve().parents[1]
pytestmark = pytest.mark.skipif(not (ROOT / ".git").exists(), reason="not a source checkout (sdist)")


def test_version_is_the_same_everywhere():
    assert importlib.metadata.version("PyCryptoQuant") == crypto_quant.__version__


def test_private_files_are_ignored():
    for name in ("config.toml", "config.toml.bak-20270101-000000", ".env", "data/store/x.parquet", "data/journal/x"):
        cmd = ["git", "check-ignore", "-q", name]  # fixed arguments, git from PATH
        out = subprocess.run(cmd, cwd=ROOT, check=False)  # ruff: ignore[subprocess-without-shell-equals-true]
        assert out.returncode == 0, name
