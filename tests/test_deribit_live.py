"""One read of each public address of Deribit that the provider uses, only for who accepted its terms.

Nobody but the user accepts them. Name a configuration file with the date in ``[providers.deribit]`` in the variable
``CRYPTO_QUANT_TEST_CONFIG``; without it nothing is sent.
"""

from __future__ import annotations

import logging
import os
import warnings
from datetime import timedelta
from pathlib import Path

import pytest

from crypto_quant.config.loader import load_settings
from crypto_quant.errors import ProviderDisabledError
from crypto_quant.models import SystemClock, conform
from crypto_quant.providers.deribit import DeribitProvider
from crypto_quant.providers.registry import build

pytestmark = pytest.mark.live


def test_deribit_answers_as_expected(caplog):
    path = os.environ.get("CRYPTO_QUANT_TEST_CONFIG")
    if not path:
        pytest.skip("CRYPTO_QUANT_TEST_CONFIG names no file in which you accepted the terms of Deribit")
    try:
        provider = build("deribit", load_settings(Path(path)))
    except ProviderDisabledError as error:
        pytest.skip(str(error))
    assert isinstance(provider, DeribitProvider)
    now = SystemClock().now()
    chain = provider.option_chain("BTC")
    recent = provider.trades("BTC", now - timedelta(hours=1), now)
    gaps = (*chain.gaps, *recent.gaps)
    if any(gap.reason == "geo" for gap in gaps):
        pytest.skip("Deribit does not answer from here")
    assert [gap for gap in gaps if not gap.detail.startswith("BTC_USDC")] == []
    assert len(conform("option_quotes", chain.frame))
    assert len(conform("trades", recent.frame))
    old = provider.trades("BTC", now - timedelta(days=3), now - timedelta(days=3) + timedelta(minutes=10))
    assert [gap for gap in old.gaps if gap.reason not in {"empty", "retired"}] == []
    # Not known yet: whether either host has the trades of USDC options. A quiet market is no failure; what each host
    # gave is shown in the summary of the run.
    for host, end in (("www", now), ("history", now - timedelta(days=3))):
        usdc = provider.trades("BTC_USDC", end - timedelta(hours=12), end)
        if host == "www":  # a failure of the history host is an answer to the question too
            assert [gap for gap in usdc.gaps if gap.reason != "empty"] == []
        said = f"BTC_USDC on {host}: {len(usdc.frame)} trades, gaps {[gap.reason for gap in usdc.gaps]}"
        warnings.warn(said, stacklevel=1)
    said = [record.getMessage() for record in caplog.records if record.levelno >= logging.WARNING]
    assert [line for line in said if "clock" in line or "no option" in line] == []
