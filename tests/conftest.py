"""Shared fixtures."""

from __future__ import annotations

import pytest


@pytest.fixture(autouse=True)
def _no_package_env(monkeypatch):
    """Tests never see the developer's CRYPTO_QUANT_* variables.

    With them set, a test would read, and could repair, the developer's real configuration file.
    """
    for name in ("CRYPTO_QUANT_CONFIG", "CRYPTO_QUANT_LIVE_ACCOUNT"):
        monkeypatch.delenv(name, raising=False)


@pytest.fixture(autouse=True)
def _no_forced_colour(monkeypatch):
    """Tests see plain output even where colour is forced (GitHub Actions, Jupyter, a developer's FORCE_COLOR)."""
    for name in ("FORCE_COLOR", "PY_COLORS", "GITHUB_ACTIONS"):
        monkeypatch.delenv(name, raising=False)
