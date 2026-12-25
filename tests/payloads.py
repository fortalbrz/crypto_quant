"""Invented answers of the venues: the shape of their payloads with made-up names and numbers, and a scripted session.

No recorded answer of a venue is in the repository.
"""

from __future__ import annotations

import io
import json
import socket
from collections.abc import Mapping
from datetime import UTC, datetime, timedelta
from typing import Any
from urllib.parse import parse_qsl

import requests
import urllib3
from requests.adapters import BaseAdapter, HTTPAdapter
from urllib3.exceptions import MaxRetryError, NameResolutionError

START = datetime(2026, 1, 5, 12, tzinfo=UTC)
LISTED = 1_700_000_000_000  # ms: 2023-11-14
EXPIRY = 1_900_000_000_000  # ms: 2030-03-17
NEVER = 4_133_404_800_000  # ms: the year 2100, which a perpetual has as its delivery date
SPOT_HOST, FUTURES_HOST = "api.binance.com", "fapi.binance.com"
SPOT_PATH = f"{SPOT_HOST}/api/v3/exchangeInfo"
FUTURES_PATH = f"{FUTURES_HOST}/fapi/v1/exchangeInfo"
FUNDING_PATH = f"{FUTURES_HOST}/fapi/v1/fundingInfo"
STATE_PATH = f"{SPOT_HOST}/sapi/v1/system/status"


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
    """Answers each host and path with its status and JSON body."""

    def __init__(self, answers: Mapping[str, tuple[int, Any]], asked: list[str]) -> None:
        super().__init__()
        self.answers, self.asked = dict(answers), asked

    def send(self, request, stream=False, timeout=None, verify=True, cert=None, proxies=None):
        url = urllib3.util.parse_url(request.url)
        where = f"{url.host}{url.path}"
        self.asked.append(where)
        status, body = self.answers[where]
        raw = urllib3.HTTPResponse(
            body=io.BytesIO(json.dumps(body).encode()), status=status, preload_content=False, decode_content=False
        )
        return HTTPAdapter().build_response(request, raw)

    def close(self) -> None:
        pass


def session(answers: Mapping[str, tuple[int, Any]], host: str, asked: list[str]) -> requests.Session:
    """A session that sends nothing and has the answers of one host only; ``asked`` gets what is asked of it."""
    made = requests.Session()
    made.mount("https://", Script({where: found for where, found in answers.items() if where.startswith(host)}, asked))
    return made


def spot_symbol(symbol: str = "AAAUSDT", base: str = "AAA", status: str = "TRADING", tick: str = "0.01000000") -> dict:
    return {
        "symbol": symbol,
        "status": status,
        "baseAsset": base,
        "quoteAsset": "USDT",
        "filters": [
            {"filterType": "PRICE_FILTER", "tickSize": tick},
            {"filterType": "LOT_SIZE", "minQty": "0.00200000", "stepSize": "0.00100000"},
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
        "marginAsset": "BNFCR",
        "filters": [
            {"filterType": "PRICE_FILTER", "tickSize": "0.0010"},
            {"filterType": "LOT_SIZE", "minQty": "0.3", "stepSize": "0.1"},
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
    where = {"spot": SPOT_PATH, "futures": FUTURES_PATH, "funding": FUNDING_PATH, "state": STATE_PATH}
    return {where[name]: answer for name, answer in made.items()}


WWW_HOST, HISTORY_HOST = "www.deribit.com", "history.deribit.com"
CHAIN, INDEX = "get_book_summary_by_currency", "get_index_price"
TRADES = "get_last_trades_by_currency_and_time"
EPOCH = datetime(1970, 1, 1, tzinfo=UTC)


def millis(stamp: datetime) -> int:
    return (stamp - EPOCH) // timedelta(milliseconds=1)


def option_summary(name: str = "BTC-5JAN27-100000-C", **other: Any) -> dict:
    """One row of a chain; the values differ, so that a field read from its neighbour shows."""
    row = {
        "instrument_name": name,
        "bid_price": 0.011,
        "ask_price": 0.013,
        "mark_price": 0.012,
        "mid_price": 0.0125,
        "last": 0.077,
        "mark_iv": 58.0,
        "underlying_price": 50_100.0,
        "open_interest": 12.0,
        "volume": 33.0,
    }
    return row | other


def option_trade(number: int = 1, at: int = 0, name: str = "BTC-5JAN27-100000-C", **other: Any) -> dict:
    """One trade at ``at`` milliseconds since 1970."""
    row = {
        "trade_id": f"T{number}",
        "trade_seq": number + 7,
        "instrument_name": name,
        "timestamp": at,
        "price": 0.021,
        "mark_price": 0.022,
        "iv": 61.0,
        "index_price": 50_200.0,
        "amount": 0.5,
        "contracts": 0.7,
        "direction": "buy",
    }
    return row | other


class Venue:
    """Deribit, invented: both hosts have the same trades, and each answers from the query.

    ``fail`` replaces answers by ``(host, method)``: a status and a body, ``"unresolved"`` for a host whose name
    cannot be resolved, or a function of the query that gives one of these, or None for the usual answer.
    """

    def __init__(
        self,
        clock: Clock,
        trades: list | None = None,
        chains: Mapping[str, list] | None = None,
        index: Mapping[str, float] | None = None,
    ) -> None:
        self.clock, self.trades = clock, trades or []
        self.chains = {"BTC": [option_summary()], "USDC": []} if chains is None else dict(chains)
        self.index = {"btc_usd": 50_000.0, "eth_usd": 3_000.0} if index is None else dict(index)
        self.fail: dict[tuple[str, str], Any] = {}
        self.asked: list[tuple[str, str, dict[str, str]]] = []
        self.clock_error = timedelta(0)
        self.end_included = True  # whether a trade at end_timestamp is served; which the venue does is not known
        self.lag = 0.0  # seconds that pass before each answer

    def session(self, host: str) -> requests.Session:
        made = requests.Session()
        made.mount("https://", _Deribit(self, host))
        return made

    def answer(self, host: str, method: str, query: dict[str, str]) -> Any:
        self.clock.sleep(self.lag)
        found = self.fail.get((host, method))
        found = found(query) if callable(found) else found
        if found is not None:
            return found
        now = {"usOut": millis(self.clock.now() + self.clock_error) * 1000, "jsonrpc": "2.0"}
        if method == CHAIN:
            return 200, now | {"result": self.chains[query["currency"]]}
        if method == INDEX:
            price = self.index[query["index_name"]]
            return 200, now | {"result": {"index_price": price, "estimated_delivery_price": price + 1}}
        assert method == TRADES, method
        low, high = int(query["start_timestamp"]), int(query["end_timestamp"])
        mine = [
            trade
            for trade in self.trades
            if (
                ("_USDC-" in trade["instrument_name"])
                if query["currency"] == "USDC"
                else trade["instrument_name"].startswith(f"{query['currency']}-")
            )
            and low <= trade["timestamp"] < high + self.end_included
        ]
        mine.sort(key=lambda trade: trade["timestamp"])
        count = int(query["count"])
        return 200, now | {"result": {"trades": mine[:count], "has_more": len(mine) > count}}


class _Deribit(BaseAdapter):
    """The transport of one host: a request for another host is a mistake of the client."""

    def __init__(self, venue: Venue, host: str) -> None:
        super().__init__()
        self.venue, self.host = venue, host

    def send(self, request, stream=False, timeout=None, verify=True, cert=None, proxies=None):
        url = urllib3.util.parse_url(request.url)
        assert url.host == self.host, f"the client of {self.host} asked {url.host}"
        prefix, _, method = (url.path or "").rpartition("/")
        assert prefix == "/api/v2/public", url.path
        query = dict(parse_qsl(url.query or ""))
        self.venue.asked.append((url.host, method, query))
        found = self.venue.answer(url.host, method, query)
        if found == "unresolved":
            why = NameResolutionError(url.host, None, socket.gaierror("no such host"))  # pyrefly: ignore[bad-argument-type]
            raise requests.ConnectionError(MaxRetryError(None, url.path, why))  # pyrefly: ignore[bad-argument-type]
        status, body = found
        raw = urllib3.HTTPResponse(  # bytes: a body that no encoder would write
            body=io.BytesIO(body if isinstance(body, bytes) else json.dumps(body).encode()),
            status=status,
            preload_content=False,
            decode_content=False,
        )
        return HTTPAdapter().build_response(request, raw)

    def close(self) -> None:
        pass
