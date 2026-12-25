"""Binance: the public instruments and the status of the venue (design 6.2 and 7.2). No key and no account.

Spot and USD-M futures, each with its own HTTP client, asked one after the other. Nothing is kept between calls: a spot
pair in a break and a symbol that is not trading yet are left out, so that ``changes`` leaves what is stored as it is.

A symbol with a type or a state that nobody here knows is left out with a warning. One that cannot be read is left out
and is also a gap. A missing funding schedule would be stored as a change, so without the funding information the
perpetuals are left out, with a gap, and so is one perpetual that the information misses while it has not ended, with a
warning only. ``maintenance_tiers`` is empty, as the venue gives them only to a key, and the fees are the standard ones
of ``instruments.toml``. ``asset_id`` is the base asset as the venue writes it.
"""

from __future__ import annotations

import logging
from collections import Counter
from collections.abc import Callable, Iterable, Mapping
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from types import MappingProxyType
from typing import Any

import pandas as pd

from crypto_quant._redact import clean
from crypto_quant.errors import SchemaError
from crypto_quant.instruments import (
    AssetClass,
    FundingSchedule,
    InstrumentSpec,
    Kind,
    Tick,
    load_asset_map,
    make_id,
    standard_fees,
    to_rows,
)
from crypto_quant.licence import Licence
from crypto_quant.models import Batch, Download, Gap, GapReason, conform, empty_frame
from crypto_quant.providers._http import Fetched, Http

__all__ = [
    "SPOT_PER_SECOND",
    "BinanceProvider",
]

logger = logging.getLogger(__name__)

# The venue allows one address 6000 of request weight a minute on spot (research of 2026-12-24, note on market data),
# and spot exchangeInfo, the heaviest request made here, weighs 20 (its header x-mbx-used-weight, read on 2026-12-25).
SPOT_PER_SECOND = 5

_SPOT = "https://api.binance.com/api/v3/exchangeInfo"
_STATE = "https://api.binance.com/sapi/v1/system/status"
_FUTURES = "https://fapi.binance.com/fapi/v1/exchangeInfo"
_FUNDING = "https://fapi.binance.com/fapi/v1/fundingInfo"
_SOURCE = "binance:rest"
_EPOCH = datetime(1970, 1, 1, tzinfo=UTC)
_NOT_YET: frozenset[str] = frozenset({"PENDING_TRADING"})
_ENDED = frozenset({"DELIVERING", "DELIVERED", "SETTLING", "CLOSE"})
_FUTURES_STATES = _ENDED | {"TRADING", "PRE_DELIVERING", "PRE_SETTLE"}
_KINDS: Mapping[str, Kind] = MappingProxyType(
    {"PERPETUAL": "perp", "TRADIFI_PERPETUAL": "perp", "CURRENT_QUARTER": "future", "NEXT_QUARTER": "future"}
)
# By underlyingType; None: a coin, whose class the asset map says.
_CLASSES: Mapping[str, AssetClass | None] = MappingProxyType(
    {
        "COIN": None,
        **dict.fromkeys(("EQUITY", "HK_EQUITY", "KR_EQUITY", "TW_EQUITY", "CN_EQUITY", "COMMODITY", "FX"), "tradfi"),
        "INDEX": "index",
        "PREMARKET": "premarket",
    }
)
_STATES = ("normal", "maintenance")  # by the status of the system, 0 and 1
_NAMED = 10  # symbols of a list that are written out
# Characters of a number, and its power of ten. No price, size or rate comes near; without the bound, a text such as
# "1E+99999999" is written out digit by digit and takes all the memory.
_WIDEST = 40


class BinanceProvider:
    """The public data of Binance: the table ``instruments`` of spot and USD-M futures, and ``venue_status``."""

    name: str = "binance"
    licences: Mapping[str, Licence] = MappingProxyType(
        {
            # Binance API Market Data Terms v1.0.
            "rest": Licence(
                storage="local",
                automated=True,
                terms_url="https://bin.bnbstatic.com/static/cms/cg08ou2ak0tn7mcplvfg/file/"
                "357e770240217327e18cb0709bffb5012253c00efaa7b52eb96add4d2fdb99c9.pdf",
                read_on=date(2026, 12, 24),
            ),
            # Binance Vision Dataset Terms v1.1: free and ad-free charts, no sharing of models, no hosting.
            "archive": Licence(
                storage="local",
                publish_charts=True,
                allow_ml=True,
                allow_index=True,
                automated=True,
                terms_url="https://github.com/binance/binance-public-data/blob/master/TERMS_AND_CONDITIONS.md",
                read_on=date(2026, 12, 24),
            ),
        }
    )

    def __init__(self, spot: Http, futures: Http) -> None:
        """Take one client for each host.

        Args:
            spot: For ``api.binance.com``; it keeps to ``SPOT_PER_SECOND``.
            futures: For ``fapi.binance.com``.
        """
        self._spot = spot
        self._futures = futures

    def instruments(self) -> Batch:
        """The spot pairs that trade, and the contracts of USD-M futures that trade or have ended.

        Returns:
            The rows of the table ``instruments``, seen now. ``valid_from`` of a contract is its listing date at the
            venue, that of a spot pair the time of this snapshot. A perpetual that the funding information misses has
            no row until it has ended by our clock.
        """
        spot = self._spot.get_json(_SPOT)
        futures = self._futures.get_json(_FUTURES)
        funding = self._futures.get_json(_FUNDING) if futures.reason is None else None
        now = self._futures.clock.now()
        gaps: list[Gap] = []
        downloads: list[Download] = []
        schedules = None if funding is None else _schedules(funding, now, gaps, downloads)

        absent: list[str] = []

        def pair(entry: Mapping[str, Any]) -> InstrumentSpec | None:
            return _pair(entry, now)

        def contract(entry: Mapping[str, Any]) -> InstrumentSpec | None:
            return _contract(entry, now, schedules, absent)

        frames = [
            to_rows(_specs(fetched, read, now, gaps, downloads), source=_SOURCE, basis=basis, now=now)
            for fetched, read, basis in ((spot, pair, "first_seen"), (futures, contract, "venue"))
        ]
        frames = [frame for frame in frames if len(frame)]
        if absent:
            logger.warning("no funding information for perpetuals that have not ended; left out: %s", _listed(absent))
        rows = conform("instruments", pd.concat(frames)) if frames else empty_frame("instruments")
        return Batch(rows, tuple(gaps), tuple(downloads))

    def status(self) -> Batch:
        """Whether the system of the venue works or is under maintenance.

        Returns:
            One row of the table ``venue_status``, of the item "system"; none, and a gap, when the venue does not say.
        """
        fetched = self._spot.get_json(_STATE)
        now = fetched.received_at
        payload = fetched.payload if isinstance(fetched.payload, dict) else {}
        code = payload.get("status")
        known = type(code) is int and 0 <= code < len(_STATES)
        downloads = _download(fetched, int(known))
        if not known:
            return Batch(empty_frame("venue_status"), (_gap(fetched, now, "no status of the system"),), downloads)
        row = {
            "venue": self.name,
            "source": _SOURCE,
            **dict.fromkeys(("period_end", "available_at", "first_seen_at", "retrieved_at"), now),
            "pit": "seen",
            "item": "system",
            "state": _STATES[code],
            "detail": clean("" if (said := payload.get("msg")) is None else str(said)),
        }
        return Batch(conform("venue_status", pd.DataFrame([row])), (), downloads)


def _download(fetched: Fetched, rows: int) -> tuple[Download, ...]:
    """The record of an answer that had a body, with the rows that were taken from it."""
    return () if fetched.download is None else (replace(fetched.download, rows=rows),)


def _gap(fetched: Fetched, now: datetime, wrong: str) -> Gap:
    """Why an answer gave nothing: the reason of the request, or what is wrong with its body."""
    reason: GapReason = fetched.reason or "error"
    detail = fetched.detail or f"{fetched.download.url if fetched.download else 'the answer'}: {wrong}"
    said = fetched.error_body.get("msg") if isinstance(fetched.error_body, dict) else None
    if said:
        detail = f"{detail}: {clean(str(said))}"
    logger.warning("gap: %s", detail)
    return Gap(now, now, reason, detail)


def _listed(symbols: list[str]) -> str:
    """Symbols as they may be shown; of a long list the first ones and the count of the others."""
    shown = clean(", ".join(map(repr, symbols[:_NAMED])))
    more = len(symbols) - _NAMED
    return f"{shown} and {more} more" if more > 0 else shown


def _warn_twice(symbols: Iterable[object]) -> None:
    """One warning for the symbols that an answer has more than once."""
    twice = [name for name, count in Counter(name for name in symbols if isinstance(name, str)).items() if count > 1]
    if twice:
        logger.warning("listed more than once; the last one wins: %s", _listed(twice))


def _schedules(
    fetched: Fetched, now: datetime, gaps: list[Gap], downloads: list[Download]
) -> Mapping[str, FundingSchedule | None] | None:
    """The funding schedule of each symbol, None for one that cannot be read.

    None for all when the answer names no symbol: then a gap says so, as it does for single rows without one.
    """
    payload = fetched.payload
    if not (isinstance(payload, list) and payload):
        gap = _gap(fetched, now, "no funding information")
        gaps.append(replace(gap, reason="empty") if payload == [] else gap)
        downloads += _download(fetched, 0)
        return None
    found: dict[str, FundingSchedule | None] = {}
    nameless = 0
    _warn_twice(row.get("symbol") for row in payload if isinstance(row, dict))
    for row in payload:
        symbol = row.get("symbol") if isinstance(row, dict) else None
        if isinstance(symbol, str) and symbol:
            found[symbol] = _schedule(row)
        else:
            nameless += 1
    downloads += _download(fetched, len(found))
    if nameless:
        gaps.append(_gap(fetched, now, f"{nameless} rows name no symbol"))
    return found or None


def _schedule(row: Mapping[str, Any]) -> FundingSchedule | None:
    """The schedule of one row of the funding information, or None when it cannot be read."""
    try:
        cap, floor = (_number(row[name]) for name in ("adjustedFundingRateCap", "adjustedFundingRateFloor"))
        hours = row["fundingIntervalHours"]
        return FundingSchedule(hours, cap, floor, None, "mark") if type(hours) is int and hours > 0 else None
    except (KeyError, TypeError, ValueError, ArithmeticError):
        return None


def _specs(
    fetched: Fetched,
    read: Callable[[Mapping[str, Any]], InstrumentSpec | None],
    now: datetime,
    gaps: list[Gap],
    downloads: list[Download],
) -> list[InstrumentSpec]:
    """The specifications of one list of symbols; what is left out is warned about once for each cause."""
    payload = fetched.payload
    entries = payload.get("symbols") if isinstance(payload, dict) else None
    if not (isinstance(entries, list) and entries):
        gap = _gap(fetched, now, "no list of symbols")
        gaps.append(replace(gap, reason="empty") if entries == [] else gap)
        downloads += _download(fetched, 0)
        return []
    _warn_twice(entry.get("symbol") for entry in entries if isinstance(entry, dict))
    found: dict[str, InstrumentSpec] = {}
    unknown: dict[str, list[str]] = {}
    broken: list[str] = []
    for entry in entries:
        symbol = str(entry.get("symbol")) if isinstance(entry, dict) else "?"
        try:
            spec = read(entry)
        except _UnknownError as error:
            unknown.setdefault(clean(str(error)), []).append(symbol)
        except _NoIdError:
            unknown.setdefault("a symbol that no id can hold", []).append(symbol)
        except (KeyError, TypeError, ValueError, ArithmeticError, AttributeError, SchemaError):
            broken.append(symbol)
        else:
            if spec is not None:
                found[spec.instrument_id] = spec
    for why, symbols in unknown.items():
        logger.warning("%s; left out: %s", why, _listed(symbols))
    if broken:
        detail = f"{len(broken)} symbols cannot be read and are left out: {_listed(broken)}"
        logger.warning("%s", detail)
        gaps.append(Gap(now, now, "error", detail))
    downloads += _download(fetched, len(found))
    return list(found.values())


class _UnknownError(Exception):
    """A type or a state that nobody here knows."""


class _NoIdError(Exception):
    """A symbol that no id can hold."""


def _unknown(name: str, value: object) -> _UnknownError:
    return _UnknownError(f"nobody knows the {name} {value!r}")


def _pair(entry: Mapping[str, Any], now: datetime) -> InstrumentSpec | None:
    """A spot pair; None for one that does not trade."""
    status = entry["status"]
    if status in _NOT_YET or status == "BREAK":
        return None
    if status != "TRADING":
        raise _unknown("status", status)
    base = _text(entry["baseAsset"])
    quote = _text(entry["quoteAsset"])
    filters = _filters(entry)
    return _spec(
        entry,
        "spot",
        now,
        asset_class=load_asset_map().asset_class(base),
        base=base,
        quote=quote,
        settle=quote,
        min_notional=_positive(filters["NOTIONAL"]["minNotional"], zero=True),
        funding_schedule=None,
        expiry=None,
        valid_to=None,
    )


def _contract(
    entry: Mapping[str, Any],
    now: datetime,
    schedules: Mapping[str, FundingSchedule | None] | None,
    absent: list[str],
) -> InstrumentSpec | None:
    """A contract of USD-M futures; None for one that does not trade yet, and for a perpetual without funding.

    A perpetual that the funding information misses and that has not been delivered is added to ``absent``.
    """
    status = entry["status"]
    if status in _NOT_YET:
        return None
    if status not in _FUTURES_STATES:
        raise _unknown("status", status)
    if (kind := _KINDS.get(entry["contractType"])) is None:
        raise _unknown("contractType", entry["contractType"])
    if entry["underlyingType"] not in _CLASSES:
        raise _unknown("underlyingType", entry["underlyingType"])
    delivery, listed = _instant(entry["deliveryDate"]), _instant(entry["onboardDate"])
    if delivery <= listed:  # such as 0, which would end a perpetual in 1970
        raise ValueError("its delivery is not after its listing")
    ended = status in _ENDED or (kind == "future" and delivery <= now)
    schedule = None
    if kind == "perp":
        if schedules is None:
            return None
        symbol = entry["symbol"]
        if symbol in schedules:
            schedule = schedules[symbol]
            if schedule is None:
                raise ValueError("its funding information cannot be read")
        elif delivery > now:
            absent.append(symbol)
            return None
        else:
            ended = True  # the closing row: ``changes`` keeps the stored schedule
    base = _text(entry["baseAsset"])
    return _spec(
        entry,
        kind,
        listed,
        asset_class=_CLASSES[entry["underlyingType"]] or load_asset_map().asset_class(base),
        base=base,
        quote=_text(entry["quoteAsset"]),
        settle=_text(entry["marginAsset"]),
        min_notional=_positive(_filters(entry)["MIN_NOTIONAL"]["notional"], zero=True),
        funding_schedule=schedule,
        expiry=delivery if kind == "future" else None,
        valid_to=delivery if ended else None,
    )


def _spec(entry: Mapping[str, Any], kind: Kind, valid_from: datetime, **other: Any) -> InstrumentSpec:
    """The parts that spot pairs and contracts share."""
    symbol = entry["symbol"]
    try:
        instrument_id = make_id("binance", kind, symbol, load_asset_map().listing("binance", symbol, valid_from))
    except SchemaError:
        raise _NoIdError from None
    filters = _filters(entry)
    return InstrumentSpec(
        instrument_id=instrument_id,
        venue="binance",
        symbol=symbol,
        kind=kind,
        asset_id=other["base"],
        inverse=False,
        multiplier=Decimal(1),
        qty_unit="base",
        qty_step=_positive(filters["LOT_SIZE"]["stepSize"]),
        min_qty=_positive(filters["LOT_SIZE"]["minQty"], zero=True),
        price_rule=Tick(_positive(filters["PRICE_FILTER"]["tickSize"])),
        calendar="24x7",
        strike=None,
        option_type=None,
        fee_schedule=standard_fees("binance", kind),
        maintenance_tiers=(),
        valid_from=valid_from,
        **other,
    )


def _filters(entry: Mapping[str, Any]) -> Mapping[str, Mapping[str, Any]]:
    return {found["filterType"]: found for found in entry["filters"]}


def _text(value: object) -> str:
    if not (isinstance(value, str) and value and value.isprintable()):
        raise ValueError(value)
    return value


def _number(value: object) -> Decimal:
    """A number that the venue writes as a text, exactly."""
    if not isinstance(value, str):
        raise TypeError(value)
    if len(value) > _WIDEST:
        raise ValueError(value)
    number = Decimal(value)
    if not number.is_finite() or abs(number.adjusted()) > _WIDEST:
        raise ValueError(value)
    return number


def _positive(value: object, *, zero: bool = False) -> Decimal:
    """A size: above zero, or with ``zero`` not below it; the venue writes 0 for a filter that is off."""
    number = _number(value)
    if number < 0 or (number == 0 and not zero):
        raise ValueError(value)
    return number


def _instant(milliseconds: object) -> datetime:
    if type(milliseconds) is not int:
        raise TypeError(milliseconds)
    return _EPOCH + timedelta(milliseconds=milliseconds)
