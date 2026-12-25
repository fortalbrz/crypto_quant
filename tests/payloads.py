"""Invented answers of the venues: the shape of their payloads with made-up names and numbers, and a scripted session.

No recorded answer of a venue is in the repository.
"""

from __future__ import annotations

import io
import json
from collections.abc import Mapping
from datetime import UTC, datetime, timedelta
from typing import Any

import requests
import urllib3
from requests.adapters import BaseAdapter, HTTPAdapter

START = datetime(2026, 1, 5, 12, tzinfo=UTC)
LISTED = 1_700_000_000_000  # ms: 2023-11-14
EXPIRY = 1_900_000_000_000  # ms: 2030-03-17
NEVER = 4_133_404_800_000  # ms: the year 2100, which a perpetual has as its delivery date


class Clock:
    """A clock and a timer that only a sleep, or the test, moves."""

    def __init__(self) -> None:
        self.time, self.passed = START, 0.0

    def now(self) -> datetime:
        return self.time

    def sleep(self, seconds: float) -> None:
        self.time += timedelta(seconds=seconds)
        self.passed += seconds


class Script(BaseAdapter):
    """Answers each path with its status and JSON body."""

    def __init__(self, answers: Mapping[str, tuple[int, Any]]) -> None:
        super().__init__()
        self.answers, self.asked = dict(answers), []

    def send(self, request, stream=False, timeout=None, verify=True, cert=None, proxies=None):
        path = urllib3.util.parse_url(request.url).path or ""
        self.asked.append(path)
        status, body = self.answers[path]
        raw = urllib3.HTTPResponse(
            body=io.BytesIO(json.dumps(body).encode()), status=status, preload_content=False, decode_content=False
        )
        return HTTPAdapter().build_response(request, raw)

    def close(self) -> None:
        pass


def session(answers: Mapping[str, tuple[int, Any]]) -> requests.Session:
    """A session that sends nothing."""
    made = requests.Session()
    made.mount("https://", Script(answers))
    return made


def spot_symbol(symbol: str = "AAAUSDT", base: str = "AAA", status: str = "TRADING", tick: str = "0.01000000") -> dict:
    return {
        "symbol": symbol,
        "status": status,
        "baseAsset": base,
        "quoteAsset": "USDT",
        "filters": [
            {"filterType": "PRICE_FILTER", "tickSize": tick},
            {"filterType": "LOT_SIZE", "minQty": "0.00100000", "stepSize": "0.00100000"},
            {"filterType": "NOTIONAL", "minNotional": "7.00000000"},
        ],
    }


def futures_symbol(
    symbol: str = "BBBUSDT",
    base: str = "BBB",
    contract: str = "PERPETUAL",
    underlying: str = "COIN",
    status: str = "TRADING",
    delivery: int = NEVER,
    listed: int = LISTED,
) -> dict:
    return {
        "symbol": symbol,
        "status": status,
        "contractType": contract,
        "underlyingType": underlying,
        "onboardDate": listed,
        "deliveryDate": delivery,
        "baseAsset": base,
        "quoteAsset": "USDT",
        "marginAsset": "USDT",
        "filters": [
            {"filterType": "PRICE_FILTER", "tickSize": "0.0010"},
            {"filterType": "LOT_SIZE", "minQty": "0.1", "stepSize": "0.1"},
            {"filterType": "MIN_NOTIONAL", "notional": "6"},
        ],
    }


def funding_row(symbol: str = "BBBUSDT", hours: int = 4) -> dict:
    return {
        "symbol": symbol,
        "fundingIntervalHours": hours,
        "adjustedFundingRateCap": "0.02000000",
        "adjustedFundingRateFloor": "-0.02000000",
    }


def answers(
    spot: list | None = None,
    futures: list | None = None,
    funding: list | None = None,
    status: int = 0,
    **paths: tuple[int, Any],
) -> dict[str, tuple[int, Any]]:
    """Every answer of Binance; ``spot``, ``futures``, ``funding`` and ``state`` in ``paths`` replace a whole one."""
    made = {
        "spot": (200, {"symbols": [spot_symbol()] if spot is None else spot}),
        "futures": (200, {"symbols": [futures_symbol()] if futures is None else futures}),
        "funding": (200, [funding_row()] if funding is None else funding),
        "state": (200, {"status": status, "msg": "normal" if status == 0 else "system maintenance"}),
    }
    made.update(paths)
    where = {
        "spot": "/api/v3/exchangeInfo",
        "futures": "/fapi/v1/exchangeInfo",
        "funding": "/fapi/v1/fundingInfo",
        "state": "/sapi/v1/system/status",
    }
    return {where[name]: answer for name, answer in made.items()}
