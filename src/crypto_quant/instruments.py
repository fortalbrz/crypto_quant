"""Dated specifications of instruments, the classes of assets and the standard fees (design 6.2).

A backtest must use the tick size, the contract size and the fees that were in force on each day, and must say when it
only assumes them. The table ``instruments`` keeps one row per ``(instrument_id, valid_from)``; ``changes`` says which
rows a new snapshot adds, and ``Specs`` reads the row in force at a time. A ``Decimal`` is stored as exact text and a
nested value as JSON text with sorted keys; nothing passes through a float.

An ``instrument_id`` is ``"{venue}:{kind}:{symbol}"``, with ``#2``, ``#3`` when a venue reuses a symbol.
"""

from __future__ import annotations

import json
import logging
import re
import tomllib
from bisect import bisect_right
from collections.abc import Iterable, Mapping
from dataclasses import asdict, dataclass, fields, replace
from datetime import UTC, date, datetime, time
from decimal import Decimal, InvalidOperation
from functools import cache
from importlib import resources
from types import MappingProxyType
from typing import Any, Literal, cast, get_args

import pandas as pd

from crypto_quant.errors import AmbiguousSpecError, DataNotFoundError, SchemaError
from crypto_quant.models import conform, empty_frame, utc

__all__ = [
    "AssetClass",
    "AssetMap",
    "FeeSchedule",
    "FundingSchedule",
    "InstrumentSpec",
    "Kind",
    "PriceRule",
    "Reuse",
    "SignificantFigures",
    "SpecAt",
    "Specs",
    "Tick",
    "Tier",
    "canonical",
    "changes",
    "load_asset_map",
    "make_id",
    "parse_id",
    "standard_fees",
    "to_rows",
]

logger = logging.getLogger(__name__)

Kind = Literal["spot", "perp", "future", "option", "token"]
AssetClass = Literal["crypto", "stable", "wrapped", "tradfi", "index", "premarket"]

_VENUE = re.compile(r"[a-z0-9_]+")
_LISTING = re.compile(r"[1-9][0-9]*")
_BASES = ("venue", "first_seen")


def _finite(value: object) -> Decimal:
    if not isinstance(value, Decimal) or not value.is_finite():
        raise SchemaError(f"not a finite Decimal: {value!r}")
    return value


def canonical(value: Decimal) -> str:
    """The one text of a number: no exponent, no trailing zero, exact whatever the decimal context.

    Args:
        value: A finite ``Decimal``.

    Returns:
        Such as ``"0.01"`` for ``0.01000000`` and ``"100"`` for ``1E+2``; ``"0"`` for every zero. Anything but a
        finite ``Decimal`` is a ``SchemaError``.
    """
    text = format(_finite(value), "f")  # without a precision, "f" never rounds
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return "0" if text == "-0" else text


def _decimal(text: object) -> Decimal:
    """A stored text as an exact ``Decimal``; a number that is not a text was not written by this package."""
    if isinstance(text, str):
        try:
            return _finite(Decimal(text))
        except InvalidOperation:
            pass
    raise SchemaError(f"not the text of a number: {text!r}")


def _is_symbol(symbol: str) -> bool:
    return bool(symbol) and symbol.isprintable() and not any(c in ":#" or c.isspace() for c in symbol)


def make_id(venue: str, kind: Kind, symbol: str, listing: int = 1) -> str:
    """Build an ``instrument_id``.

    Args:
        venue: Lower-case letters, digits and ``_``.
        kind: One of ``Kind``.
        symbol: As the venue writes it: printable characters other than ``:``, ``#`` and blanks.
        listing: 1 for the first listing of the symbol at the venue, which is not written.

    Returns:
        Such as ``"binance:spot:AAAUSDT#2"``.

    Raises:
        SchemaError: A part that an id cannot hold.
    """
    if not (_VENUE.fullmatch(venue) and kind in get_args(Kind) and _is_symbol(symbol) and listing >= 1):
        raise SchemaError(f"no instrument id can be made of {venue!r}, {kind!r}, {symbol!r}, listing {listing!r}")
    suffix = "" if listing == 1 else f"#{listing}"
    return f"{venue}:{kind}:{symbol}{suffix}"


def parse_id(instrument_id: str) -> tuple[str, Kind, str, int]:
    """Split an ``instrument_id`` into venue, kind, symbol and listing.

    Args:
        instrument_id: An id as ``make_id`` writes it.

    Returns:
        ``(venue, kind, symbol, listing)``.

    Raises:
        SchemaError: Not such an id; ``#1`` is never written.
    """
    parts = instrument_id.split(":")
    if len(parts) == 3:
        venue, kind, rest = parts
        symbol, mark, number = rest.partition("#")
        listed = _LISTING.fullmatch(number) and int(number) > 1
        if _VENUE.fullmatch(venue) and kind in get_args(Kind) and _is_symbol(symbol) and (listed or not mark):
            return venue, cast("Kind", kind), symbol, int(number) if mark else 1
    raise SchemaError(f"not an instrument id: {instrument_id!r}")


@dataclass(frozen=True)
class Tick:
    """Prices are multiples of ``size``."""

    size: Decimal

    def __post_init__(self) -> None:
        """Refuse what is not a finite ``Decimal``."""
        _finite(self.size)


@dataclass(frozen=True)
class SignificantFigures:
    """Prices have at most ``n`` significant figures and ``max_decimals`` decimals."""

    n: int
    max_decimals: int


PriceRule = Tick | SignificantFigures


@dataclass(frozen=True)
class FundingSchedule:
    """How a perpetual pays funding: every ``interval_h`` hours, with the limits and the interest as fractions."""

    interval_h: int
    cap: Decimal | None
    floor: Decimal | None
    interest: Decimal | None
    payment_price: Literal["mark", "oracle"]

    def __post_init__(self) -> None:
        """Refuse a rate that is not a finite ``Decimal``."""
        for value in (self.cap, self.floor, self.interest):
            if value is not None:
                _finite(value)


@dataclass(frozen=True)
class FeeSchedule:
    """Maker and taker fees as fractions of the notional, and the day on which somebody read them."""

    maker: Decimal
    taker: Decimal
    read_on: date

    def __post_init__(self) -> None:
        """Refuse a fee that is not a finite ``Decimal``."""
        _finite(self.maker)
        _finite(self.taker)


@dataclass(frozen=True)
class Tier:
    """A margin tier: up to a notional of ``up_to`` (None: no limit), the maintenance rate and the deducted amount."""

    up_to: Decimal | None
    rate: Decimal
    amount: Decimal

    def __post_init__(self) -> None:
        """Refuse what is not a finite ``Decimal``."""
        if self.up_to is not None:
            _finite(self.up_to)
        _finite(self.rate)
        _finite(self.amount)


@dataclass(frozen=True)
class InstrumentSpec:
    """What an instrument is from ``valid_from`` (included) to ``valid_to`` (excluded; None: still in force)."""

    instrument_id: str
    venue: str
    symbol: str
    kind: Kind
    asset_id: str
    asset_class: AssetClass
    base: str
    quote: str
    settle: str
    inverse: bool
    multiplier: Decimal
    qty_unit: Literal["base", "contract", "quote"]
    qty_step: Decimal
    min_qty: Decimal
    min_notional: Decimal
    price_rule: PriceRule
    calendar: str
    expiry: datetime | None
    strike: Decimal | None
    option_type: Literal["C", "P"] | None
    funding_schedule: FundingSchedule | None
    fee_schedule: FeeSchedule
    maintenance_tiers: tuple[Tier, ...]
    valid_from: datetime
    valid_to: datetime | None

    def __post_init__(self) -> None:
        """Check the id against the parts and the numbers, and hold the stamps in UTC.

        Raises:
            SchemaError: The id does not name this venue, kind and symbol; a stamp without a time zone; a number that
                is not a finite ``Decimal``.
        """
        if parse_id(self.instrument_id)[:3] != (self.venue, self.kind, self.symbol):
            raise SchemaError(f"{self.instrument_id!r} does not name {self.venue!r}, {self.kind!r}, {self.symbol!r}")
        for value in (self.multiplier, self.qty_step, self.min_qty, self.min_notional):
            _finite(value)
        if self.strike is not None:
            _finite(self.strike)
        object.__setattr__(self, "valid_from", utc(self.valid_from))
        for name in ("expiry", "valid_to"):
            if getattr(self, name) is not None:
                object.__setattr__(self, name, utc(getattr(self, name)))


def _plain(value: object) -> str:
    """What ``json.dumps`` cannot write itself: a ``Decimal`` and a day."""
    if isinstance(value, Decimal):
        return canonical(value)
    if isinstance(value, date):
        return value.isoformat()
    raise TypeError(f"not a value of a specification: {value!r}")


def _json(value: object) -> str:
    return json.dumps(value, default=_plain, sort_keys=True, separators=(",", ":"))


def _row(spec: InstrumentSpec) -> dict[str, object]:
    row = {field.name: getattr(spec, field.name) for field in fields(spec)}
    for name in ("multiplier", "qty_step", "min_qty", "min_notional", "strike"):
        row[name] = None if row[name] is None else canonical(row[name])
    funding = spec.funding_schedule
    row["price_rule"] = _json(asdict(spec.price_rule))
    row["funding_schedule"] = None if funding is None else _json(asdict(funding))
    row["fee_schedule"] = _json(asdict(spec.fee_schedule))
    row["maintenance_tiers"] = _json([asdict(tier) for tier in spec.maintenance_tiers])
    return row


def to_rows(specs: Iterable[InstrumentSpec], *, source: str, basis: str, now: datetime) -> pd.DataFrame:
    """Turn the specifications of a snapshot into rows of the table ``instruments``.

    Args:
        specs: The specifications, seen now.
        source: Where they come from, such as ``"binance:rest"``.
        basis: What ``valid_from`` of these specifications is: ``"venue"``, the listing date that the venue gives, so
            that the instrument did not exist before; ``"first_seen"``, only the time at which we first saw it, so that
            an earlier time is answered with these values, marked as assumed.
        now: When the snapshot was taken: ``first_seen_at``, ``available_at`` and ``retrieved_at``.

    Returns:
        The rows, as ``conform`` gives them, with ``pit = "seen"``.

    Raises:
        SchemaError: An unknown basis, a time without a zone, or two rows with the same key.
    """
    if basis not in _BASES:
        raise SchemaError(f"the basis of valid_from is {' or '.join(map(repr, _BASES))}, not {basis!r}")
    stamp = utc(now)
    seen = {
        "source": source,
        "available_at": stamp,
        "first_seen_at": stamp,
        "retrieved_at": stamp,
        "pit": "seen",
        "valid_from_basis": basis,
    }
    rows = [_row(spec) | seen for spec in specs]
    return conform("instruments", pd.DataFrame(rows, dtype=object)) if rows else empty_frame("instruments")


def _stored(rows: pd.DataFrame) -> pd.DataFrame:
    """Rows of the table without exact copies, sorted by id, ``valid_from`` and ``retrieved_at``."""
    return conform("instruments", rows.drop_duplicates())


def _differs(old: pd.Series, new: pd.Series) -> pd.Series:
    """Where two columns differ; missing on both sides is equal."""
    return old.ne(new).fillna(True).astype(bool) & ~(old.isna() & new.isna())


def _without_day(fees: object) -> object:
    """A fee schedule without ``read_on``, which says when somebody looked and not what the venue charges."""
    if not isinstance(fees, str):
        return fees
    try:
        values = dict(json.loads(fees))
    except (TypeError, ValueError) as error:
        raise SchemaError(f"a stored fee schedule cannot be read: {fees!r}") from error
    values.pop("read_on", None)
    return _json(values)


def _values_differ(old: pd.DataFrame, new: pd.DataFrame) -> pd.Series:
    """Where a field of the specification, other than ``valid_from`` and ``valid_to``, differs."""
    differs = pd.Series(False, index=new.index)
    for field in fields(InstrumentSpec):
        name = field.name
        if name in {"instrument_id", "valid_from", "valid_to"}:
            continue
        if name == "fee_schedule":
            differs |= _differs(old[name].map(_without_day), new[name].map(_without_day))
        else:
            differs |= _differs(old[name], new[name])
    return differs


def changes(stored: pd.DataFrame, snapshot: pd.DataFrame) -> pd.DataFrame:
    """The rows that a snapshot adds to the stored ones.

    Each instrument of the snapshot is compared with its latest stored row. A new instrument is taken as it is. A field
    other than ``valid_from`` and ``valid_to`` that differs, or a closed row that the snapshot shows open, starts a row
    at the time of the snapshot. An end that the snapshot gives closes the stored row: the row is repeated with that
    ``valid_to``; so are the stored values when the instrument ended before its new values were seen. An instrument that
    is not in the snapshot is left alone. A snapshot row that is not later than the stored one adds nothing, with a
    warning when it differs.

    Args:
        stored: The rows of the table, in any order, with any versions and copies.
        snapshot: One row for each instrument, as ``to_rows`` gives them.

    Returns:
        Only the new rows, to be appended to the stored ones.

    Raises:
        SchemaError: Rows that do not fit the table, or two rows of one instrument in the snapshot.
    """
    stored = _stored(stored)
    snapshot = _stored(snapshot)
    if snapshot["instrument_id"].duplicated().any():
        raise SchemaError("a snapshot has one row for each instrument")
    new = snapshot.set_index("instrument_id", drop=False)
    latest = stored.drop_duplicates("instrument_id", keep="last").set_index("instrument_id", drop=False)
    known = new.index.isin(latest.index)
    first = new[~known]
    new = new[known]
    old = latest.loc[new.index]

    later = new["retrieved_at"] > stored.groupby("instrument_id")["retrieved_at"].max().loc[new.index]
    # Not before the stored row: a change seen before the listing belongs to the announced row.
    start = new["retrieved_at"].where(new["retrieved_at"] > old["valid_from"], old["valid_from"])
    changed = _values_differ(old, new)
    moved = _differs(old["valid_to"], new["valid_to"])
    ended = new["valid_to"].notna() & (new["valid_to"] <= start)
    came_back = old["valid_to"].notna() & new["valid_to"].isna()
    opened = later & ~ended & (changed | came_back)
    closed = later & moved & new["valid_to"].notna() & (ended | ~changed)

    for instrument_id in new.index[~later & (changed | moved)]:
        logger.warning("%s: a snapshot that is not later than the stored row differs; it is ignored", instrument_id)
    for instrument_id in new.index[opened & came_back]:
        logger.warning("%s: an instrument that had an end came back", instrument_id)

    rows = new[opened].assign(valid_from=start[opened])
    # A later start is only when we saw the change; an announced row keeps what its start is.
    rows["valid_from_basis"] = old["valid_from_basis"][opened].where(
        start[opened] <= old["valid_from"][opened], "first_seen"
    )
    seen = ["source", "available_at", "first_seen_at", "retrieved_at", "pit", "valid_to"]
    closing = old[closed].assign(**{name: new[name][closed] for name in seen})
    parts = [part for part in (first, rows, closing) if not part.empty]
    if not parts:
        return empty_frame("instruments")
    return conform("instruments", pd.concat(parts, ignore_index=True))


def _optional(value: Any) -> Any:
    return None if pd.isna(value) else value


def _moment(value: Any) -> datetime | None:
    return None if pd.isna(value) else pd.Timestamp(value).to_pydatetime()


def _spec(row: Mapping[Any, Any]) -> InstrumentSpec:
    """A row of the table as a specification."""
    try:
        return _read(row)
    except (AttributeError, KeyError, TypeError, ValueError) as error:
        raise SchemaError(f"{row['instrument_id']}: a stored specification cannot be read") from error


def _read(row: Mapping[Any, Any]) -> InstrumentSpec:
    values = {field.name: _optional(row[field.name]) for field in fields(InstrumentSpec)}
    for name in ("multiplier", "qty_step", "min_qty", "min_notional"):
        values[name] = _decimal(values[name])
    values["strike"] = None if values["strike"] is None else _decimal(values["strike"])
    for name in ("expiry", "valid_from", "valid_to"):
        values[name] = _moment(row[name])
    values["inverse"] = bool(values["inverse"])
    rule = json.loads(row["price_rule"])
    values["price_rule"] = Tick(_decimal(rule["size"])) if "size" in rule else SignificantFigures(**rule)
    if values["funding_schedule"] is not None:
        funding = json.loads(row["funding_schedule"])
        for name in ("cap", "floor", "interest"):
            funding[name] = None if funding[name] is None else _decimal(funding[name])
        values["funding_schedule"] = FundingSchedule(**funding)
    fees = json.loads(row["fee_schedule"])
    values["fee_schedule"] = FeeSchedule(
        _decimal(fees["maker"]), _decimal(fees["taker"]), date.fromisoformat(fees["read_on"])
    )
    values["maintenance_tiers"] = tuple(
        Tier(
            None if tier["up_to"] is None else _decimal(tier["up_to"]),
            _decimal(tier["rate"]),
            _decimal(tier["amount"]),
        )
        for tier in json.loads(row["maintenance_tiers"])
    )
    return InstrumentSpec(**values)


@dataclass(frozen=True)
class SpecAt:
    """The specification in force at a time; ``assumed`` when it was first seen after that time."""

    spec: InstrumentSpec
    assumed: bool


@dataclass(frozen=True)
class _History:
    """The rows of one instrument, one per ``valid_from``, in that order."""

    starts: tuple[datetime, ...]
    specs: tuple[InstrumentSpec, ...]
    first_seen: tuple[datetime, ...]
    listed: bool  # True: the first start is the listing date, so nothing existed before it


class Specs:
    """The specifications of the table ``instruments``, read by time."""

    def __init__(self, rows: pd.DataFrame) -> None:
        """Index the rows: the latest version of each ``(instrument_id, valid_from)``.

        An open ``valid_to`` ends where the next row starts, and no interval reaches into the next one.

        Rows that do not fit the table are a ``SchemaError``.

        Args:
            rows: Rows of the table, in any order, with any versions and copies. They are not modified.
        """
        table = _stored(rows)
        key = ["instrument_id", "valid_from"]
        first_seen = table.groupby(key)["first_seen_at"].min()  # in the order of the key, as the latest rows are
        latest = table.drop_duplicates(key, keep="last")
        found: dict[str, list[tuple[InstrumentSpec, datetime, str]]] = {}
        for row, seen in zip(latest.to_dict("records"), first_seen, strict=True):
            item = (_spec(row), cast("datetime", _moment(seen)), row["valid_from_basis"])
            found.setdefault(row["instrument_id"], []).append(item)
        self._histories = {instrument_id: _history(items) for instrument_id, items in found.items()}

    def _history_of(self, instrument_id: str) -> _History:
        history = self._histories.get(instrument_id)
        if history is None:
            raise DataNotFoundError(f"there is no specification of {instrument_id}")
        return history

    def at(self, instrument_id: str, t: datetime) -> SpecAt:
        """The specification in force at ``t``.

        Args:
            instrument_id: The instrument.
            t: A time with a zone.

        Returns:
            The specification with ``valid_from <= t < valid_to``. Before the first row of an instrument whose listing
            date is unknown, the first row. ``assumed`` is True when the row was first seen after ``t``. A ``t``
            without a time zone is a ``SchemaError``.

        Raises:
            DataNotFoundError: An unknown instrument, one not listed yet at ``t``, or one that had ended.
        """
        moment = utc(t)
        history = self._history_of(instrument_id)
        position = bisect_right(history.starts, moment) - 1
        if position < 0:
            if history.listed:
                raise DataNotFoundError(f"{instrument_id} was not listed yet at {moment.isoformat()}")
            position = 0
        spec = history.specs[position]
        if spec.valid_to is not None and moment >= spec.valid_to:
            raise DataNotFoundError(f"{instrument_id} had ended at {moment.isoformat()}")
        return SpecAt(spec, moment < history.first_seen[position])

    def only(self, instrument_id: str) -> InstrumentSpec:
        """The specification of an instrument that has only one.

        Args:
            instrument_id: The instrument.

        Returns:
            Its specification. An unknown instrument is a ``DataNotFoundError``.

        Raises:
            AmbiguousSpecError: More than one row, so that a date is needed: use ``at``.
        """
        specs = self._history_of(instrument_id).specs
        if len(specs) > 1:
            raise AmbiguousSpecError(f"{instrument_id} has {len(specs)} specifications; ask for one at a time")
        return specs[0]


def _history(items: list[tuple[InstrumentSpec, datetime, str]]) -> _History:
    """The history of one instrument from its ``(spec, first seen, basis)`` in the order of ``valid_from``."""
    specs = [spec for spec, _, _ in items]
    for position, following in enumerate(specs[1:]):
        end = specs[position].valid_to
        until = following.valid_from if end is None else min(end, following.valid_from)
        specs[position] = replace(specs[position], valid_to=until)
    return _History(
        tuple(spec.valid_from for spec in specs),
        tuple(specs),
        tuple(seen for _, seen, _ in items),
        items[0][2] == "venue",
    )


@dataclass(frozen=True)
class Reuse:
    """From ``start`` on, ``symbol`` at ``venue`` names its listing number ``listing``."""

    venue: str
    symbol: str
    start: datetime
    listing: int


@dataclass(frozen=True)
class AssetMap:
    """Which assets are not plain coins, and which symbols were used again; reviewed by hand on ``reviewed_on``."""

    reviewed_on: date
    stables: frozenset[str]
    wrapped: Mapping[str, str]  # the asset that each one wraps
    tradfi: frozenset[str]
    reused: tuple[Reuse, ...]

    def asset_class(self, asset: str) -> AssetClass:
        """The class of a ticker, written in capitals; an asset of no list counts as ``"crypto"``."""
        if asset in self.stables:
            return "stable"
        if asset in self.wrapped:
            return "wrapped"
        return "tradfi" if asset in self.tradfi else "crypto"

    def listing(self, venue: str, symbol: str, t: datetime) -> int:
        """Which listing of ``symbol`` at ``venue`` is meant at ``t``, for ``make_id``; 1 unless it was used again."""
        moment = utc(t)
        return max(
            (
                reuse.listing
                for reuse in self.reused
                if (reuse.venue, reuse.symbol) == (venue, symbol) and reuse.start <= moment
            ),
            default=1,
        )


@cache
def _shipped() -> tuple[AssetMap, Mapping[tuple[str, str], FeeSchedule]]:
    """``instruments.toml``, read once."""
    data = tomllib.loads((resources.files("crypto_quant") / "instruments.toml").read_text(encoding="utf-8"))
    names = AssetMap(
        data["reviewed_on"],
        frozenset(data["stables"]),
        MappingProxyType(data["wrapped"]),
        frozenset(data["tradfi"]),
        tuple(
            Reuse(entry["venue"], entry["symbol"], datetime.combine(entry["from"], time(), UTC), entry["listing"])
            for entry in data["reused"]
        ),
    )
    fees = {
        (venue, kind): FeeSchedule(_decimal(entry["maker"]), _decimal(entry["taker"]), entry["read_on"])
        for venue, kinds in data["fees"].items()
        for kind, entry in kinds.items()
    }
    return names, MappingProxyType(fees)


def load_asset_map() -> AssetMap:
    """The asset map that ships with the package."""
    return _shipped()[0]


def standard_fees(venue: str, kind: Kind) -> FeeSchedule:
    """The standard fees of a venue: the lowest tier, without a discount for paying in a token.

    Args:
        venue: Such as ``"binance"``.
        kind: One of ``Kind``.

    Returns:
        The fees that ``instruments.toml`` holds, with the day on which they were read.

    Raises:
        DataNotFoundError: The file holds no fees for this venue and kind.
    """
    fees = _shipped()[1].get((venue, kind))
    if fees is None:
        raise DataNotFoundError(f"no standard fees are known for {venue!r}, {kind!r}")
    return fees
