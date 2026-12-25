"""An invented market to test everything with: no network, no account, the same numbers for the same seed (design 7.1).

``World`` draws every path once, over its whole length, with one child of the seed sequence for each asset; a request
only cuts it. ``SyntheticProvider`` serves a world as of the time of its clock: nothing that was not available then.

The coins are ``AAA`` to ``DDD``, quoted in the invented stable coin ``USDX``. Days are counted from the start, from 0:
``USDX`` falls to 0.90 dollars on day 45, the funding interval of ``BBB`` goes from 8 h to 4 h on day 30, ``CCC`` ends
on day 60, ``DDD`` ends on day 20 and its symbol is listed again as another coin on day 35, and the venue is down from
05:00 to 08:00 on day 10.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, replace
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from types import MappingProxyType
from typing import Any

import numpy as np
import pandas as pd

from crypto_quant.backend import array_module
from crypto_quant.errors import DataNotFoundError, SchemaError
from crypto_quant.instruments import (
    FeeSchedule,
    FundingSchedule,
    InstrumentSpec,
    Kind,
    Tick,
    Tier,
    canonical,
    make_id,
    to_rows,
)
from crypto_quant.licence import Licence
from crypto_quant.models import Batch, Clock, Gap, GapReason, conform, empty_frame, utc
from crypto_quant.special import norm_cdf, norm_pdf

__all__ = [
    "SyntheticProvider",
    "World",
]

_VENUE = "synthetic"
_SOURCE = "synthetic:world"

_EPOCH = datetime(1970, 1, 1, tzinfo=UTC)
_MICROSECOND = timedelta(microseconds=1)
_HOUR = 3_600_000_000  # in microseconds, like every instant inside this module
_DAY = 24 * _HOUR
_YEAR = 365 * _DAY

# A new asset goes at the end: each one draws from the child of the seed sequence at its position.
_ASSETS = ("USDX", "AAA", "BBB", "CCC", "DDD", "DDD2")
_COINS: Mapping[str, tuple[float, float]] = MappingProxyType(  # dollar price at the start, volatility of a year
    {"AAA": (100.0, 0.6), "BBB": (10.0, 0.8), "CCC": (1.0, 1.0), "DDD": (5.0, 0.9), "DDD2": (2.0, 1.2)}
)
_OUTAGE = (10 * 24 + 5, 10 * 24 + 8)  # hours since the start
_DEPEG = (45 * 24, 45 * 24 + 12, 46 * 24 + 12)  # USDX starts to fall, is at 0.90, is back
_SWITCH = 30 * 24  # BBB pays funding every 4 h after it
_CCC_END, _DDD_END, _DDD_AGAIN = 60, 20, 35  # days
_FUTURE_EXPIRY = 90  # days
_OPTION_EXPIRIES = (60, 90, 120)  # days
_STRIKES = tuple(range(60, 150, 10))
_SIDES = ("C", "P")
_CARRY = 0.08  # of a year: how far a future and a forward stand above the spot
_OI_DELAY = 8 * _HOUR
_BLOCK_DELAY = 8 * _HOUR
_TINY = 1e-16  # no price of an option is zero
_PRICE_TYPES = ("trade", "mark", "index")

Columns = dict[str, np.ndarray]


def _micros(instant: datetime) -> int:
    return (instant - _EPOCH) // _MICROSECOND


def _instant(micros: int) -> datetime:
    return _EPOCH + timedelta(microseconds=micros)


def _stamps(micros: np.ndarray) -> pd.DatetimeIndex:
    return pd.DatetimeIndex(np.asarray(micros, dtype="int64").view("datetime64[us]")).tz_localize("UTC")


def _ohlc(close: np.ndarray, first: float, up: np.ndarray, down: np.ndarray) -> Columns:
    """Bars of hours that follow each other: each opens where the one before closed."""
    opened = np.concatenate(([first], close[:-1]))
    return {
        "open": opened,
        "high": np.maximum(opened, close) * (1 + 0.002 * np.abs(up)),
        "low": np.minimum(opened, close) * (1 - 0.002 * np.abs(down)),
        "close": close,
    }


def _smile(forward: Any, strike: Any) -> Any:
    moneyness = np.log(strike / forward)
    return 0.6 - 0.1 * moneyness + 0.4 * moneyness**2


def _black_76(forward: Any, strike: Any, years: Any, vol: Any, is_call: Any) -> Columns:
    """Prices in coin and Greeks of the value in USDX, without discounting; ``theta`` is of one day."""
    xp = array_module("cpu")
    total = vol * np.sqrt(years)
    d1 = np.log(forward / strike) / total + total / 2
    d2 = d1 - total
    call = norm_cdf(d1, xp) - strike / forward * norm_cdf(d2, xp)
    put = strike / forward * norm_cdf(-d2, xp) - norm_cdf(-d1, xp)
    density = norm_pdf(d1, xp)
    return {
        "price": np.maximum(np.where(is_call, call, put), _TINY),
        "delta": np.where(is_call, norm_cdf(d1, xp), -norm_cdf(-d1, xp)),
        "gamma": density / (forward * total),
        "vega": forward * density * np.sqrt(years),
        "theta": -forward * density * vol / (2 * np.sqrt(years)) / 365,
    }


@dataclass(frozen=True)
class _Listing:
    """One instrument of the world, with its paths over all hours; None: it has no such data."""

    versions: tuple[InstrumentSpec, ...]  # the true specifications, the oldest first
    born: int
    died: int | None
    bars: Mapping[str, Columns]  # by price type
    funding: Columns | None = None
    open_interest: Columns | None = None


def _spec(
    kind: Kind,
    symbol: str,
    asset: str,
    valid_from: datetime,
    *,
    listing: int = 1,
    valid_to: datetime | None = None,
    **other: Any,
) -> InstrumentSpec:
    values: dict[str, Any] = {
        "base": asset,
        "quote": "USDX",
        "settle": "USDX",
        "inverse": False,
        "expiry": None,
        "strike": None,
        "option_type": None,
        "funding_schedule": None,
        "maintenance_tiers": (Tier(None, Decimal("0.005"), Decimal(0)),) if kind in {"perp", "future"} else (),
    }
    return InstrumentSpec(
        instrument_id=make_id(_VENUE, kind, symbol, listing),
        venue=_VENUE,
        symbol=symbol,
        kind=kind,
        asset_id=asset,
        asset_class="crypto",
        multiplier=Decimal(1),
        qty_unit="base",
        qty_step=Decimal("0.001"),
        min_qty=Decimal("0.001"),
        min_notional=Decimal(5),
        price_rule=Tick(Decimal("0.0001")),
        calendar="24x7",
        fee_schedule=FeeSchedule(Decimal("0.001"), Decimal("0.001"), date(2026, 12, 25)),
        valid_from=valid_from,
        valid_to=valid_to,
        **{**values, **other},
    )


class World:
    """An invented market of ``days`` days from ``start``; nothing in it changes after it is built.

    Args:
        seed: Zero or more; the same seed, start and length give the same numbers.
        start: A midnight in UTC.
        days: One or more.

    Raises:
        SchemaError: A seed, start or length that no world can have.
    """

    def __init__(self, seed: int, start: datetime = datetime(2024, 1, 1, tzinfo=UTC), days: int = 90) -> None:
        for name, value, least in (("seed", seed, 0), ("days", days, 1)):
            if not isinstance(value, int) or isinstance(value, bool) or value < least:
                raise SchemaError(f"the {name} of a world is a whole number of at least {least}, not {value!r}")
        start = utc(start)
        if _micros(start) % _DAY:
            raise SchemaError(f"a world starts at a midnight in UTC, not at {start.isoformat()}")
        self.seed, self.start, self.days = seed, start, days
        self.end = start + timedelta(days=days)
        self._first = _micros(start)
        hours = days * 24
        # The start of each hour; it ends one hour later.
        self._hours = self._first + np.arange(hours, dtype="int64") * _HOUR
        children = np.random.SeedSequence(seed).spawn(len(_ASSETS))
        rngs = dict(zip(_ASSETS, map(np.random.default_rng, children), strict=True))
        self._usdx = self._stable(rngs["USDX"])
        self._listings: dict[str, _Listing] = {}
        trades: list[Columns] = []
        for asset in _COINS:
            self._coin(asset, rngs[asset], trades)
        self._trades = {name: np.concatenate([part[name] for part in trades]) for name in trades[0]}
        for columns in self._arrays():
            for array in columns.values():
                array.setflags(write=False)

    def _arrays(self) -> list[Columns]:
        found = [self._trades, {"usdx": self._usdx, "hours": self._hours, "spot": self._spot}, self._chain]
        for listing in self._listings.values():
            found += [*listing.bars.values(), listing.funding or {}, listing.open_interest or {}]
        return found

    def _stable(self, rng: np.random.Generator) -> np.ndarray:
        """The dollar price of USDX at the end of each hour."""
        end = np.arange(1, len(self._hours) + 1)
        depth = np.interp(end, _DEPEG, (0.0, 1.0, 0.0))
        return np.where(depth > 0, 1 - 0.1 * depth, 1 + 0.0005 * rng.standard_normal(len(end)))

    def _coin(self, asset: str, rng: np.random.Generator, trades: list[Columns]) -> None:
        """Draw everything of one coin: the price first, then each instrument, in a fixed order."""
        first_price, vol = _COINS[asset]
        hours = len(self._hours)
        steps = vol * np.sqrt(_HOUR / _YEAR) * rng.standard_normal(hours) - vol**2 * _HOUR / _YEAR / 2
        spot = first_price * np.exp(np.cumsum(steps)) / self._usdx  # in USDX
        index = _ohlc(spot, first_price, rng.standard_normal(hours), rng.standard_normal(hours))
        start, after = self.start, lambda day: self.start + timedelta(days=day)
        pair = f"{asset}USDX"
        if asset in {"AAA", "BBB"}:
            self._add(rng, trades, (_spec("spot", pair, asset, start),), index)
        if asset in {"AAA", "BBB", "CCC"}:
            schedule = FundingSchedule(8, Decimal("0.02"), Decimal("-0.02"), Decimal("0.0001"), "mark")
            ends = after(_CCC_END) if asset == "CCC" else None
            versions = (_spec("perp", pair, asset, start, valid_to=ends, funding_schedule=schedule),)
            if asset == "BBB":
                faster = FundingSchedule(4, schedule.cap, schedule.floor, schedule.interest, "mark")
                versions += (_spec("perp", pair, asset, after(30), funding_schedule=faster),)
            self._add(rng, trades, versions, index, carry=0.0)
        if asset == "AAA":
            expiry = after(_FUTURE_EXPIRY)
            symbol = f"{pair}-{expiry:%y%m%d}"
            versions = (_spec("future", symbol, asset, start, valid_to=expiry, expiry=expiry),)
            self._add(rng, trades, versions, index, carry=_CARRY)
            self._options(rng, trades, spot, first_price)
        if asset == "DDD":
            self._add(rng, trades, (_spec("spot", pair, asset, start, valid_to=after(_DDD_END)),), index)
        if asset == "DDD2":  # another coin that took the symbol of DDD
            versions = (_spec("spot", "DDDUSDX", asset, after(_DDD_AGAIN), listing=2, base="DDD"),)
            self._add(rng, trades, versions, index)

    def _add(
        self,
        rng: np.random.Generator,
        trades: list[Columns],
        versions: tuple[InstrumentSpec, ...],
        index: Columns,
        *,
        carry: float | None = None,
    ) -> None:
        """One instrument; ``carry`` None is a spot, whose market is the index, else a perpetual or a future."""
        spec, hours = versions[0], len(self._hours)
        born = _micros(spec.valid_from)
        died = None if versions[-1].valid_to is None else _micros(versions[-1].valid_to)
        expiry = None if spec.expiry is None else _micros(spec.expiry)
        traded, bars, mark = index, {}, None
        if carry is not None:
            left = 0.0 if expiry is None else np.maximum(expiry - self._hours - _HOUR, 0) / _YEAR
            noise = 0.0005 * rng.standard_normal(hours)
            premium = carry * left
            first = index["open"][0]
            traded = _ohlc(
                index["close"] * (1 + premium + noise), first, rng.standard_normal(hours), rng.standard_normal(hours)
            )
            # The mark stands at the whole carry, with half of the noise of the trades.
            mark = _ohlc(
                index["close"] * (1 + premium + noise / 2),
                first,
                rng.standard_normal(hours),
                rng.standard_normal(hours),
            )
            bars = {"mark": mark, "index": index}
        volume = rng.lognormal(3.0, 0.5, hours)
        bars["trade"] = traded | {
            "volume_base": volume,
            "volume_quote": volume * traded["close"],
            "trades": rng.poisson(200, hours) + 1,
            "taker_buy_base": volume * rng.uniform(0.3, 0.7, hours),
        }
        funding = open_interest = None
        if spec.kind == "perp":
            funding = self._funding(rng, versions, mark["close"] if mark else index["close"])
        if carry is not None:
            held = 1000 * np.exp(np.cumsum(0.01 * rng.standard_normal(hours)))
            open_interest = {
                "period_end": self._hours + _HOUR,
                "oi_base": held,
                "oi_quote": held * traded["close"],
                "raw_value": held,
            }
        self._listings[spec.instrument_id] = _Listing(versions, born, died, bars, funding, open_interest)
        trades.append(self._instrument_trades(rng, spec.instrument_id, traded, born, died))

    def _funding(self, rng: np.random.Generator, versions: tuple[InstrumentSpec, ...], mark: np.ndarray) -> Columns:
        """One rate at the end of each interval, with the interval that ends there."""
        hours = len(self._hours)
        path = 0.0001 + 0.0002 * rng.standard_normal(hours)
        ends = np.arange(1, hours + 1)
        interval = np.full(hours, 8)
        if len(versions) > 1:
            interval[ends > _SWITCH] = 4
        due = ends % interval == 0
        stamp = self._hours[due] + _HOUR
        return {
            "period_end": stamp,
            "ts_raw": stamp,
            "rate": path[due],
            "interval_h": interval[due],
            "ref_price": mark[due],
        }

    def _times(self, rng: np.random.Generator, slots: int) -> np.ndarray:
        """``slots`` instants in each hour, in order."""
        offsets = np.sort(rng.integers(0, _HOUR, (len(self._hours), slots)), axis=1)
        return (self._hours[:, None] + offsets).ravel()

    def _instrument_trades(
        self, rng: np.random.Generator, instrument_id: str, bars: Columns, born: int, died: int | None
    ) -> Columns:
        """Up to three trades in an hour, inside its bar; many hours have none."""
        slots = 3
        shape = len(self._hours) * slots
        stamp = self._times(rng, slots)
        present = rng.random(shape) < 0.35
        low, high = np.repeat(bars["low"], slots), np.repeat(bars["high"], slots)
        price = low + rng.random(shape) * (high - low)
        nothing = np.full(shape, np.nan)
        columns = self._trade_columns(
            rng,
            stamp,
            np.full(shape, instrument_id, dtype=object),
            price,
            iv=nothing,
            mark=nothing,
            index_price=nothing,
            price_unit="USDX",
        )
        columns["is_liquidation"] = rng.random(shape) < 0.01
        keep = present & (stamp >= born) & (stamp < (stamp[-1] + 1 if died is None else died))
        return {name: values[keep] for name, values in columns.items()}

    def _trade_columns(
        self,
        rng: np.random.Generator,
        stamp: np.ndarray,
        instrument_id: np.ndarray,
        price: np.ndarray,
        *,
        price_unit: str,
        **quoted: np.ndarray,
    ) -> Columns:
        shape = len(stamp)
        block = rng.random(shape) < 0.02
        return {
            "period_end": stamp,
            "available_at": stamp + np.where(block, _BLOCK_DELAY, 0),
            "instrument_id": instrument_id,
            # Zeros in front: the key is a text, so this keeps the order of time.
            "venue_trade_id": np.array([f"{number:09d}" for number in range(shape)], dtype=object),
            "price": price,
            "price_unit": np.full(shape, price_unit, dtype=object),
            "qty_base": rng.lognormal(0.0, 1.0, shape),
            "side": np.where(rng.random(shape) < 0.5, "buy", "sell").astype(object),
            "is_block": block,
            **quoted,
        }

    def _options(self, rng: np.random.Generator, trades: list[Columns], spot: np.ndarray, first: float) -> None:
        """The options of AAA: their specifications, their open interest and their trades."""
        ids, expiries, strikes, calls = [], [], [], []
        for day in _OPTION_EXPIRIES:
            expiry = self.start + timedelta(days=day)
            for strike in _STRIKES:
                for side in _SIDES:
                    symbol = f"AAA-{expiry:%y%m%d}-{canonical(Decimal(strike))}-{side}"
                    spec = _spec(
                        "option",
                        symbol,
                        "AAA",
                        self.start,
                        valid_to=expiry,
                        expiry=expiry,
                        strike=Decimal(strike),
                        option_type=side,
                        settle="AAA",
                        inverse=True,
                    )
                    self._listings[spec.instrument_id] = _Listing((spec,), self._first, _micros(expiry), {})
                    ids.append(spec.instrument_id)
                    expiries.append(_micros(expiry))
                    strikes.append(float(strike))
                    calls.append(side == "C")
        self._chain: Columns = {
            "instrument_id": np.array(ids, dtype=object),
            "expiry": np.array(expiries),
            "strike": np.array(strikes),
            "is_call": np.array(calls),
            "oi_base": rng.uniform(1.0, 500.0, len(ids)),
        }
        self._spot = spot
        self._first_spot = first

        hours = len(self._hours)
        stamp = self._times(rng, 1)
        which = rng.integers(0, len(ids), hours)
        present = (rng.random(hours) < 0.5) & (stamp < self._chain["expiry"][which])
        years = np.maximum(self._chain["expiry"][which] - stamp, 1) / _YEAR
        before = np.concatenate(([first], spot[:-1]))  # the spot known when the trade was made
        forward = before * (1 + _CARRY * years)
        strike, is_call = self._chain["strike"][which], self._chain["is_call"][which]
        iv = _smile(forward, strike) + 0.005 * rng.standard_normal(hours)
        price = _black_76(forward, strike, years, iv, is_call)["price"]
        mark = _black_76(forward, strike, years, _smile(forward, strike), is_call)["price"]
        columns = self._trade_columns(
            rng,
            stamp,
            self._chain["instrument_id"][which],
            price,
            iv=iv,
            mark=mark,
            index_price=before,
            price_unit="AAA",
        )
        columns["is_liquidation"] = np.zeros(hours, dtype=bool)
        trades.append({name: values[present] for name, values in columns.items()})

    def _find(self, instrument_id: str) -> _Listing:
        listing = self._listings.get(instrument_id)
        if listing is None:
            raise DataNotFoundError(f"the synthetic world has no instrument {instrument_id!r}")
        return listing


def _window(start: datetime, end: datetime) -> tuple[int, int]:
    low, high = utc(start), utc(end)
    if high < low:
        raise SchemaError(f"a window ends ({high.isoformat()}) before it starts ({low.isoformat()})")
    return _micros(low), _micros(high)


def _gaps(pieces: list[tuple[int, int, GapReason, str]]) -> tuple[Gap, ...]:
    """The pieces that have a length, in the order of time."""
    return tuple(
        Gap(_instant(low), _instant(high), why, detail) for low, high, why, detail in sorted(pieces) if low < high
    )


def _nothing(table: str, low: int, high: int, detail: str) -> Batch:
    """What was asked does not exist for this instrument or asset."""
    return Batch(empty_frame(table), _gaps([(low, high, "empty", detail)]))


def _no_snapshot(table: str, now: int, detail: str, reason: GapReason = "empty") -> Batch:
    """A snapshot without a row: its gap is the instant that was asked."""
    stamp = _instant(now)
    return Batch(empty_frame(table), (Gap(stamp, stamp, reason, detail),))


class SyntheticProvider:
    """A ``World`` as a provider of the venue ``synthetic``, as of the time of its clock.

    It serves only rows that were available at ``clock.now()``, and it keeps nothing between calls, so that two threads
    can use it.
    """

    name: str = "synthetic"
    licences: Mapping[str, Licence] = MappingProxyType(
        {
            "world": Licence(
                storage="allowed",
                redistribute=True,
                publish_charts=True,
                allow_ml=True,
                allow_index=True,
                commercial=True,
                share_models=True,
                automated=True,
                retention="perpetual",
                terms_url="https://github.com/fortalbrz/crypto_quant/blob/main/LICENSE",
                read_on=date(2026, 12, 25),
            )
        }
    )

    def __init__(self, world: World, clock: Clock) -> None:
        """Serve ``world`` as of ``clock``; the clock has no default, so that no test depends on the day it runs."""
        self.world = world
        self.clock = clock

    def _now(self) -> int:
        return _micros(utc(self.clock.now()))

    def _known(self, now: int) -> int:
        """The last instant that the clock and the world allow."""
        return min(now, _micros(self.world.end))

    def _batch(self, table: str, columns: Mapping[str, Any], rows: int, now: int, gaps: tuple[Gap, ...] = ()) -> Batch:
        if not rows:
            return Batch(empty_frame(table), gaps)
        stamp = _instant(now)
        every: dict[str, Any] = {"venue": _VENUE, "source": _SOURCE, "first_seen_at": stamp, "retrieved_at": stamp}
        frame = pd.DataFrame({**every, "pit": "rule", **columns}, index=range(rows))
        return Batch(conform(table, frame), gaps)

    def _holes(
        self, low: int, high: int, born: int, died: int | None, now: int, *, stamped: bool, outage: bool
    ) -> tuple[Gap, ...]:
        """Why a window has stretches without rows.

        ``stamped``: the rows are told apart by the instant at which they end, so that one can stand at ``died`` and at
        the last instant known; else by the start of their hour.
        """
        known = self._known(now)
        limit = known + 1 if stamped else known - (known - self.world._first) % _HOUR  # the first instant without a row
        pieces: list[tuple[int, int, GapReason, str]] = [(low, min(high, born), "empty", "not listed yet")]
        if died is not None and died <= known:
            gone = died + 1 if stamped else died
            pieces.append((max(low, gone), high, "retired", ""))
        else:
            pieces.append((max(low, born, limit), high, "empty", "after the clock or the world"))
        if outage:
            down, up = (self.world._first + hour * _HOUR for hour in _OUTAGE)
            last = min(high, up, limit, high if died is None else died)
            pieces.append((max(low, born, down), last, "empty", "the venue was down"))
        return _gaps(pieces)

    def _awake(self, stamp: np.ndarray) -> np.ndarray:
        down, up = (self.world._first + hour * _HOUR for hour in _OUTAGE)
        return (stamp < down) | (stamp >= up)

    def bars(self, spec: InstrumentSpec, price_type: str, interval: str, start: datetime, end: datetime) -> Batch:
        """Hourly bars of type "trade", "mark" or "index"; a spot has trade bars only.

        Args:
            spec: An instrument of the world; only its id is read.
            price_type: "trade", "mark" or "index".
            interval: "1h".
            start: The first ``period_start``.
            end: The first ``period_start`` that is not wanted.

        Returns:
            The bars that were complete at the clock, and the gaps.

        Raises:
            SchemaError: Another price type or interval, or a window without a zone or reversed. An unknown instrument
                is a ``DataNotFoundError``.
        """
        low, high = _window(start, end)
        if price_type not in _PRICE_TYPES or interval != "1h":
            raise SchemaError(
                f"the synthetic world has bars of type {', '.join(_PRICE_TYPES)} and interval 1h, "
                f"not {price_type!r} and {interval!r}"
            )
        listing = self.world._find(spec.instrument_id)
        paths = listing.bars.get(price_type)
        if paths is None:
            return _nothing("bars", low, high, f"no {price_type} bars for this instrument")
        now, opened = self._now(), self.world._hours
        last = self._known(now) if listing.died is None else min(listing.died, self._known(now))
        keep = (opened >= max(low, listing.born)) & (opened < min(high, last)) & (opened + _HOUR <= last)
        keep &= self._awake(opened)
        closed = _stamps(opened[keep] + _HOUR)
        columns: dict[str, Any] = {
            "instrument_id": spec.instrument_id,
            "price_type": price_type,
            "interval": interval,
            "period_start": _stamps(opened[keep]),
            "period_end": closed,
            "available_at": closed,
            "is_final": True,
            **dict.fromkeys(("volume_base", "volume_quote", "taker_buy_base"), np.nan),
            "trades": None,
            **{name: values[keep] for name, values in paths.items()},
        }
        gaps = self._holes(low, high, listing.born, listing.died, now, stamped=False, outage=True)
        return self._batch("bars", columns, int(keep.sum()), now, gaps)

    def _stamped(
        self,
        table: str,
        spec: InstrumentSpec,
        paths: Columns | None,
        listing: _Listing,
        window: tuple[int, int],
        *,
        outage: bool,
        **constant: Any,
    ) -> Batch:
        """Rows that stand at instants of the life of an instrument: funding and open interest."""
        low, high = window
        if paths is None:
            return _nothing(table, low, high, f"this {spec.kind} has no {table}")
        now, stamp = self._now(), paths["period_end"]
        last = self._known(now) if listing.died is None else min(listing.died, self._known(now))
        keep = (stamp >= low) & (stamp < high) & (stamp > listing.born) & (stamp <= last)
        if outage:
            keep &= self._awake(stamp)
        columns: dict[str, Any] = {"instrument_id": spec.instrument_id, **constant}
        columns |= {name: values[keep] for name, values in paths.items()}
        for name in ("period_end", "ts_raw"):
            if name in columns:
                columns[name] = _stamps(columns[name])
        columns["available_at"] = columns["period_end"]
        gaps = self._holes(low, high, listing.born, listing.died, now, stamped=True, outage=outage)
        return self._batch(table, columns, int(keep.sum()), now, gaps)

    def funding(self, spec: InstrumentSpec, start: datetime, end: datetime) -> Batch:
        """The realised funding of a perpetual, one row at each stamp of its schedule.

        Args:
            spec: An instrument of the world; only its id is read.
            start: The first ``period_end``.
            end: The first ``period_end`` that is not wanted.

        Returns:
            The rows and the gaps. An unknown instrument is a ``DataNotFoundError``.
        """
        window = _window(start, end)
        listing = self.world._find(spec.instrument_id)
        return self._stamped(
            "funding", spec, listing.funding, listing, window, outage=False, kind="realised", ref_kind="mark"
        )

    def open_interest(self, spec: InstrumentSpec, start: datetime, end: datetime) -> Batch:
        """The open interest of a perpetual or future at the end of each hour.

        Args:
            spec: An instrument of the world; only its id is read.
            start: The first ``period_end``.
            end: The first ``period_end`` that is not wanted.

        Returns:
            The rows and the gaps. An unknown instrument is a ``DataNotFoundError``.
        """
        window = _window(start, end)
        listing = self.world._find(spec.instrument_id)
        return self._stamped(
            "open_interest", spec, listing.open_interest, listing, window, outage=True, raw_unit="base", sides_raw=1
        )

    def trades(self, scope: InstrumentSpec | str, start: datetime, end: datetime) -> Batch:
        """The trades of an instrument, or of all options of an asset; a block trade is known 8 hours later.

        Args:
            scope: An instrument of the world, or an asset id.
            start: The first ``period_end``.
            end: The first ``period_end`` that is not wanted.

        Returns:
            The trades that were available at the clock, and the gaps: an hour without a trade is none. An unknown
            instrument or asset is a ``DataNotFoundError``.
        """
        low, high = _window(start, end)
        every = self.world._trades
        if isinstance(scope, str):
            if scope not in _ASSETS:
                raise DataNotFoundError(f"the synthetic world has no asset {scope!r}, only {', '.join(_ASSETS)}")
            if scope != "AAA":
                return _nothing("trades", low, high, "this asset has no options")
            ids = self.world._chain["instrument_id"]
            born, died = self.world._first, int(self.world._chain["expiry"].max())
            keep = pd.Series(every["instrument_id"]).isin(ids).to_numpy(dtype=bool, copy=True)
        else:
            listing = self.world._find(scope.instrument_id)
            born, died = listing.born, listing.died
            keep = every["instrument_id"] == scope.instrument_id
        now, stamp = self._now(), every["period_end"]
        keep &= (stamp >= low) & (stamp < high) & (every["available_at"] <= now) & self._awake(stamp)
        columns: dict[str, Any] = {name: values[keep] for name, values in every.items()}
        columns |= {"ts_raw": _stamps(columns["period_end"]), "raw_qty": columns["qty_base"], "raw_unit": "base"}
        columns |= {name: _stamps(columns[name]) for name in ("period_end", "available_at")}
        gaps = self._holes(low, high, born, died, now, stamped=True, outage=True)
        return self._batch("trades", columns, int(keep.sum()), now, gaps)

    def series(self, series_id: str, start: datetime, end: datetime) -> Batch:
        """The series "USDX-USD": the dollar price of USDX at the end of each hour.

        Args:
            series_id: "USDX-USD".
            start: The first ``period_end``.
            end: The first ``period_end`` that is not wanted.

        Returns:
            The rows and the gaps. Another series is a ``DataNotFoundError``.
        """
        low, high = _window(start, end)
        if series_id != "USDX-USD":
            raise DataNotFoundError(f"the synthetic world has no series {series_id!r}")
        now, stamp = self._now(), self.world._hours + _HOUR
        keep = (stamp >= low) & (stamp < high) & (stamp <= self._known(now))
        closed = _stamps(stamp[keep])
        columns = {
            "series_id": series_id,
            "period_start": _stamps(stamp[keep] - _HOUR),
            "period_end": closed,
            "available_at": closed,
            "value": self.world._usdx[keep],
            "unit": "USD",
        }
        gaps = self._holes(low, high, self.world._first, None, now, stamped=True, outage=False)
        return self._batch("series", columns, int(keep.sum()), now, gaps)

    def _outside(self, table: str, now: int) -> Batch | None:
        """A snapshot of a time without a world: no row and a gap."""
        if self.world._first <= now <= _micros(self.world.end):
            return None
        return _no_snapshot(table, now, "the clock is outside the world")

    def instruments(self) -> Batch:
        """The specifications known at the clock: a later change or end is not in them.

        Returns:
            The rows of the table ``instruments``, seen now.
        """
        now = self._now()
        if outside := self._outside("instruments", now):
            return outside
        stamp = _instant(now)
        seen = []
        for listing in self.world._listings.values():
            for spec in listing.versions:
                if spec.valid_from <= stamp:
                    ended = spec.valid_to is not None and spec.valid_to <= stamp
                    # An end that is still ahead is not known yet; the expiry is.
                    seen.append(spec if ended else replace(spec, valid_to=None))
        return Batch(to_rows(seen, source=_SOURCE, basis="venue", now=stamp))

    def option_chain(self, asset_id: str) -> Batch:
        """The options of an asset that have not expired, quoted at the clock by Black-76 with a smile.

        Args:
            asset_id: An asset of the world; only "AAA" has options.

        Returns:
            The quotes, with prices in coin. An unknown asset is a ``DataNotFoundError``.
        """
        if asset_id not in _ASSETS:
            raise DataNotFoundError(f"the synthetic world has no asset {asset_id!r}")
        now = self._now()
        if outside := self._outside("option_quotes", now):
            return outside
        if asset_id != "AAA":
            return _no_snapshot("option_quotes", now, "this asset has no options")
        chain = self.world._chain
        alive = chain["expiry"] > now
        if not alive.any():
            return _no_snapshot("option_quotes", now, "every option has expired", "retired")
        hour = (now - self.world._first) // _HOUR  # the number of complete hours
        spot = self.world._spot[hour - 1] if hour else self.world._first_spot
        years = (chain["expiry"][alive] - now) / _YEAR
        forward = spot * (1 + _CARRY * years)
        strike, is_call = chain["strike"][alive], chain["is_call"][alive]
        vol = _smile(forward, strike)
        quote = _black_76(forward, strike, years, vol, is_call)
        rows = int(alive.sum())
        columns: dict[str, Any] = {
            "instrument_id": chain["instrument_id"][alive],
            "period_end": _instant(now),
            "available_at": _instant(now),
            "pit": "seen",
            "bid": _black_76(forward, strike, years, vol - 0.01, is_call)["price"],
            "ask": _black_76(forward, strike, years, vol + 0.01, is_call)["price"],
            "mark": quote["price"],
            "price_unit": asset_id,
            "bid_iv": vol - 0.01,
            "ask_iv": vol + 0.01,
            "mark_iv": vol,
            "forward": forward,
            "index_price": spot,
            "oi_base": chain["oi_base"][alive],
            "oi_period_end": _instant(now - _OI_DELAY),
            **{name: quote[name] for name in ("delta", "gamma", "vega", "theta")},
            "greeks_source": "model",
        }
        return self._batch("option_quotes", columns, rows, now)

    def status(self) -> Batch:
        """The states of the venue up to the clock, the newest last.

        Returns:
            The rows of the table ``venue_status``.
        """
        now = self._now()
        if outside := self._outside("venue_status", now):
            return outside
        down, up = (self.world._first + hour * _HOUR for hour in _OUTAGE)
        events = [(self.world._first, "ok", ""), (down, "down", "outage"), (up, "ok", "")]
        events = [event for event in events if event[0] <= self._known(now)]
        closed = _stamps(np.array([event[0] for event in events]))
        columns = {
            "period_end": closed,
            "available_at": closed,
            "item": "system",
            "state": [event[1] for event in events],
            "detail": [event[2] for event in events],
        }
        return self._batch("venue_status", columns, len(events), now)
