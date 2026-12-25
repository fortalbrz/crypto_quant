"""One request to each public address of Binance that the provider reads: no key, no account."""

from __future__ import annotations

import logging

import pytest

from crypto_quant.config.loader import load_settings
from crypto_quant.models import conform
from crypto_quant.providers.binance import BinanceProvider
from crypto_quant.providers.registry import build

pytestmark = pytest.mark.live


def test_binance_answers_as_expected(project, caplog):
    provider = build("binance", load_settings(project / "config.toml"))
    assert isinstance(provider, BinanceProvider)
    instruments, status = provider.instruments(), provider.status()
    gaps = (*instruments.gaps, *status.gaps)
    if any(gap.reason == "geo" for gap in gaps):
        pytest.skip("Binance does not answer from here")
    assert gaps == ()
    rows = conform("instruments", instruments.frame)
    assert set(rows["kind"]) == {"spot", "perp", "future"}
    assert (rows["kind"].value_counts() > 0).all()
    assert list(conform("venue_status", status.frame)["state"]) in (["normal"], ["maintenance"])
    said = [record.getMessage() for record in caplog.records if record.levelno >= logging.WARNING]
    assert [line for line in said if "nobody knows" in line] == []
