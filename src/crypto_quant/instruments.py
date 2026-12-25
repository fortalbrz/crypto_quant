"""Dated specifications of instruments, the classes of assets and the standard fees (design 6.2).

A backtest must use the tick size, the contract size and the fees that were in force on each day, and must say when it
only assumes them. A row of the table ``instruments`` is a version: "seen at ``retrieved_at``: from ``valid_from`` until
``valid_to``, these values". ``changes`` says which versions a new snapshot adds, and ``Specs`` answers for a time ``t``
from what had been seen at ``t``; an answer that rests on a version seen later is marked ``assumed``. A ``Decimal`` is
stored as exact text and a nested value as JSON text with sorted keys; nothing passes through a float.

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
from crypto_quant.models import _is_venue, conform, empty_frame, utc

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

_LISTING = re.compile(r"[1-9][0-9]*")
_BASES = ("venue", "first_seen")


def _is_int(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _whole(value: object) -> None:
    if not _is_int(value):
        raise SchemaError(f"not an int: {value!r}")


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


def _is_id_venue(venue: str) -> bool:
    return _is_venue(venue) and "-" not in venue


def _is_symbol(symbol: str) -> bool:
    return bool(symbol) and symbol.isprintable() and not any(c in ":#" or c.isspace() for c in symbol)


def make_id(venue: str, kind: Kind, symbol: str, listing: int = 1) -> str:
    """Build an ``instrument_id``.

    Args:
        venue: A venue of the store without ``-``: lower-case letters, digits and ``_``, not starting with ``_``,
            not ``"none"`` and no Windows device name.
        kind: One of ``Kind``.
        symbol: As the venue writes it: printable characters other than ``:``, ``#`` and blanks.
        listing: 1 for the first listing of the symbol at the venue, which is not written.

    Returns:
        Such as ``"binance:spot:AAAUSDT#2"``.

    Raises:
        SchemaError: A part that an id cannot hold.
    """
    named = _is_id_venue(venue) and kind in get_args(Kind) and _is_symbol(symbol)
    try:
        shown = repr(listing)
    except ValueError:  # more digits than Python turns into text
        shown = "too large to print"
        named = False
    if not (named and _is_int(listing) and listing >= 1):
        raise SchemaError(f"no instrument id can be made of {venue!r}, {kind!r}, {symbol!r}, listing {shown}")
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
    parts = instrument_id.split(":") if isinstance(instrument_id, str) else []
    if len(parts) == 3:
        venue, kind, rest = parts
        symbol, mark, number = rest.partition("#")
        try:
            listing = int(number) if _LISTING.fullmatch(number) else 1
        except ValueError:  # more digits than Python turns into a number
            listing = 0
        written = listing > 1 if mark else True
        if _is_id_venue(venue) and kind in get_args(Kind) and _is_symbol(symbol) and written:
            return venue, cast("Kind", kind), symbol, listing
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

    def __post_init__(self) -> None:
        """Refuse what is not an ``int``."""
        _whole(self.n)
        _whole(self.max_decimals)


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
        """Refuse an interval that is not an ``int`` and a rate that is not a finite ``Decimal``."""
        _whole(self.interval_h)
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
        """Refuse a fee that is not a finite ``Decimal`` and a ``read_on`` that is not a day."""
        if isinstance(self.read_on, datetime) or not isinstance(self.read_on, date):
            raise SchemaError(f"not a day: {self.read_on!r}")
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
        if not isinstance(self.price_rule, PriceRule):
            raise SchemaError(f"not a price rule: {self.price_rule!r}")
        tiers = self.maintenance_tiers
        if not (isinstance(tiers, tuple) and all(isinstance(tier, Tier) for tier in tiers)):
            raise SchemaError(f"not a tuple of Tier: {tiers!r}")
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


def _without_day(fees: object) -> str | None:
    """A stored fee schedule without ``read_on``, which says when somebody looked; None when it cannot be read."""
    try:
        values = dict(json.loads(cast("str", fees)))
    except (TypeError, ValueError):
        return None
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
            stored = old[name].map(_without_day)
            for instrument_id in stored.index[stored.isna()]:
                logger.warning("%s: the stored fee schedule cannot be read; it counts as different", instrument_id)
            differs |= stored.isna() | _differs(stored, new[name].map(_without_day))
        else:
            differs |= _differs(old[name], new[name])
    return differs


def changes(stored: pd.DataFrame, snapshot: pd.DataFrame) -> pd.DataFrame:
    """The versions that a snapshot adds to the stored ones.

    Each instrument of the snapshot is compared with the stored version seen last (then the latest ``valid_from``), and
    the first of these that applies decides; "now" is ``retrieved_at`` of the snapshot row.

    1. A new instrument is taken as it is.
    2. The stored version has ended and the snapshot has not: a new version from now, or from the listing date of the
       venue when that is later, with a warning.
    3. The snapshot gives the listing date of the venue, it differs from the stored ``valid_from``, and one of the two
       is after now: the snapshot row as it is. When the date is later than before, also the stored version with
       ``valid_to`` = the later of its ``valid_from`` and now: a listing that was still ahead did not happen (an empty
       interval), and an instrument that traded stops now and keeps its past.
    4. A field that differs (not ``read_on`` of the fees), or a planned end that was withdrawn, starts a version now
       (not before an announced ``valid_from``). An end that is new closes the stored version: it is repeated with that
       ``valid_to``, also when the instrument ended before its new values were seen.

    An instrument that is not in the snapshot is left alone. A snapshot that is not later than the stored version adds
    nothing, with a warning when it differs.

    ``stored`` must hold the rows of every store: a row says only what differs from the rows given here, so stores that
    never saw each other's rows miss a value that returns to what one of them saw last.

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
    order = ["instrument_id", "retrieved_at", "valid_from"]
    latest = stored.sort_values(order, ignore_index=True).drop_duplicates("instrument_id", keep="last")
    latest = latest.set_index("instrument_id", drop=False)
    known = new.index.isin(latest.index)
    first = new[~known]
    new = new[known]
    old = latest.loc[new.index]

    now = new["retrieved_at"]
    later = now > old["retrieved_at"]
    changed = _values_differ(old, new)
    moved_end = _differs(old["valid_to"], new["valid_to"])
    for instrument_id in new.index[~later & (changed | moved_end)]:
        logger.warning("%s: a snapshot that is not later than the stored row differs; it is ignored", instrument_id)

    old_ended = old["valid_to"].notna() & (old["valid_to"] <= now)
    back = later & old_ended & (new["valid_to"].isna() | (new["valid_to"] > now))
    for instrument_id in new.index[back]:
        logger.warning("%s: an instrument that had an end came back", instrument_id)

    listed = new["valid_from_basis"] == "venue"
    dates_differ = listed & (new["valid_from"] != old["valid_from"])
    moved_listing = later & ~back & dates_differ & ((new["valid_from"] > now) | (old["valid_from"] > now))
    delayed = moved_listing & (new["valid_from"] > old["valid_from"])

    rest = later & ~back & ~moved_listing
    # Not before the stored version: a change seen before the listing belongs to the announced one.
    start = now.where(now > old["valid_from"], old["valid_from"])
    ended = new["valid_to"].notna() & (new["valid_to"] <= start)
    withdrawn = old["valid_to"].notna() & new["valid_to"].isna()
    opened = rest & ~ended & (changed | withdrawn)
    closed = rest & moved_end & new["valid_to"].notna() & (ended | ~changed)

    again = now.where(~(listed & (new["valid_from"] > now)), new["valid_from"])
    returned = new[back].assign(valid_from=again[back])
    # A start that is not the date of the venue is only when we saw it.
    returned["valid_from_basis"] = new["valid_from_basis"][back].where(
        again[back] == new["valid_from"][back], "first_seen"
    )
    changed_rows = new[opened].assign(valid_from=start[opened])
    changed_rows["valid_from_basis"] = old["valid_from_basis"][opened].where(
        start[opened] <= old["valid_from"][opened], "first_seen"
    )
    stamps = ["source", "available_at", "first_seen_at", "retrieved_at", "pit"]
    retired = old[delayed].assign(valid_to=start[delayed], **{name: new[name][delayed] for name in stamps})
    closing = old[closed].assign(**{name: new[name][closed] for name in [*stamps, "valid_to"]})
    parts = [first, returned, new[moved_listing], retired, changed_rows, closing]
    parts = [part for part in parts if not part.empty]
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
    except (AttributeError, KeyError, SchemaError, TypeError, ValueError) as error:
        raise SchemaError(f"{row['instrument_id']}: a stored specification cannot be read: {error}") from error


def _read(row: Mapping[Any, Any]) -> InstrumentSpec:
    values = {field.name: _optional(row[field.name]) for field in fields(InstrumentSpec)}
    for name in ("multiplier", "qty_step", "min_qty", "min_notional"):
        values[name] = _decimal(values[name])
    values["strike"] = None if values["strike"] is None else _decimal(values["strike"])
    for name in ("expiry", "valid_from", "valid_to"):
        values[name] = _moment(row[name])
    if values["inverse"] is None:
        raise SchemaError("inverse is missing")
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
    """The specification in force at a time; ``assumed`` when no version seen by then says it."""

    spec: InstrumentSpec
    assumed: bool


@dataclass(frozen=True)
class _Version:
    """A stored row: seen at ``seen``, from ``spec.valid_from`` until ``spec.valid_to``, these values."""

    seen: datetime
    spec: InstrumentSpec
    listed: bool  # True: valid_from is the listing date, so nothing existed before it


@dataclass(frozen=True)
class _Answer:
    """What holds between two points of time; ``spec`` None: not in force."""

    spec: InstrumentSpec | None
    assumed: bool = False
    gone: str = "had ended"  # why there is no spec
    own: bool = False  # True: from before every valid_from, so it keeps the interval of its version


@dataclass(frozen=True)
class _Timeline:
    """The answers for one instrument: ``answers[i]`` holds from ``points[i - 1]`` until ``points[i]``."""

    points: tuple[datetime, ...]
    answers: tuple[_Answer, ...]
    intervals: tuple[InstrumentSpec, ...]


def _version(row: Mapping[Any, Any]) -> _Version:
    spec = _spec(row)
    if row["valid_from_basis"] not in _BASES:
        raise SchemaError(f"{spec.instrument_id}: the basis of valid_from is {row['valid_from_basis']!r}")
    return _Version(cast("datetime", _moment(row["retrieved_at"])), spec, row["valid_from_basis"] == "venue")


def _started(version: _Version) -> datetime:
    return version.spec.valid_from


def _known_from(version: _Version) -> datetime:
    return max(version.seen, version.spec.valid_from)


def _ended(spec: InstrumentSpec, point: datetime) -> _Answer | None:
    """No answer when the chosen version had ended by ``point``; an empty interval is a listing that did not happen."""
    if spec.valid_to is None or point < spec.valid_to:
        return None
    return _Answer(None, gone="was not listed yet" if spec.valid_to == spec.valid_from else "had ended")


def _answers(versions: list[_Version], points: list[datetime]) -> list[_Answer]:
    """The chosen version for the time before the points and for the time from each point on."""
    first_sight = min(version.seen for version in versions)
    # Before every valid_from: the version with the earliest one, unless that is a listing date of the venue.
    earliest = min(versions, key=lambda v: (v.spec.valid_from, v.seen))
    unlisted = _Answer(None, gone="was not listed yet")
    early = unlisted if earliest.listed else _Answer(earliest.spec, assumed=True, own=True)
    # An end that was already past when it was seen says that nothing was in force from it until then.
    ends = sorted((v.spec.valid_to, v.seen) for v in versions if v.spec.valid_to and v.spec.valid_to <= v.seen)
    known_order = sorted(versions, key=_known_from)
    start_order = sorted(versions, key=_started)
    seen_last = seen_first = None  # among those that had started: by the point, or ever
    known = started = ended = 0
    nothing_until = None
    answers = [early]
    for point in points:
        while known < len(known_order) and _known_from(known_order[known]) <= point:
            version = known_order[known]
            known += 1
            if seen_last is None or (version.seen, _started(version)) > (seen_last.seen, _started(seen_last)):
                seen_last = version
        while started < len(start_order) and _started(start_order[started]) <= point:
            version = start_order[started]
            started += 1
            if seen_first is None or version.seen <= seen_first.seen:  # at equal times the latest valid_from
                seen_first = version
        while ended < len(ends) and ends[ended][0] <= point:
            until = ends[ended][1]
            ended += 1
            nothing_until = until if nothing_until is None else max(nothing_until, until)
        sighted = point >= first_sight  # then only what had been seen answers
        chosen = seen_last if sighted else seen_first
        if nothing_until is not None and point < nothing_until:
            answers.append(_Answer(None))
        elif chosen is not None:
            answers.append(_ended(chosen.spec, point) or _Answer(chosen.spec, assumed=not sighted))
        else:  # seen, and nothing had started: a point before the first sight and every start is a past end, above
            answers.append(unlisted)
    return answers


def _same(one: InstrumentSpec, other: InstrumentSpec) -> bool:
    """Whether two versions hold the same values; their intervals and ``read_on`` of the fees do not count."""
    fees = replace(other.fee_schedule, read_on=one.fee_schedule.read_on)
    return one == replace(other, fee_schedule=fees, valid_from=one.valid_from, valid_to=one.valid_to)


def _timeline(versions: list[_Version]) -> _Timeline:
    """Join the neighbouring answers with equal values into intervals."""
    points = sorted({p for v in versions for p in (v.seen, v.spec.valid_from, v.spec.valid_to) if p is not None})
    answers = _answers(versions, points)
    intervals: list[InstrumentSpec] = []
    position = 1
    while position < len(answers):
        first = answers[position]
        if first.spec is None or first.own:
            position += 1
            continue
        end = position + 1
        while end < len(answers) and (spec := answers[end].spec) and not answers[end].own and _same(first.spec, spec):
            end += 1
        until = points[end - 1] if end <= len(points) else None
        for inside in range(position, end):
            spec = cast("InstrumentSpec", answers[inside].spec)
            answers[inside] = replace(
                answers[inside], spec=replace(spec, valid_from=points[position - 1], valid_to=until)
            )
        intervals.append(cast("InstrumentSpec", answers[end - 1].spec))
        position = end
    early = answers[0].spec
    if early is not None:
        # Before every valid_from, the first interval, so that nothing reaches past the later versions. The version from
        # before is that interval unless it had ended before the first of the others starts: then it keeps its values,
        # and where they differ it is an interval of its own, the earliest one.
        following = intervals[0] if intervals else None
        if following is None or following.valid_from > early.valid_from:
            end = early.valid_to
            if following is not None:
                end = following.valid_from if end is None else min(end, following.valid_from)
            if following is None or not _same(early, following):
                # An end before valid_from (seen first when it had ended): the start is unknown, so it is put at the
                # end and the interval is empty; only its valid_to says something.
                start = early.valid_from if end is None else min(early.valid_from, end)
                following = replace(early, valid_from=start, valid_to=end)
                intervals.insert(0, following)
        answers = [replace(found, spec=following) if found.own else found for found in answers]
    return _Timeline(tuple(points), tuple(answers), tuple(intervals))


class Specs:
    """The specifications of the table ``instruments``, read by time.

    Once an instrument was seen by ``t``, only the versions seen by ``t`` answer: the one seen last among those that had
    started by then, and without one it was not listed yet. Only when nothing was seen by ``t`` may a later version
    answer, marked ``assumed``: the one seen first among those that had started; before every ``valid_from``, the first
    interval (the earliest version alone when it had ended before the others and its values differ from theirs),
    unless the earliest version has a listing date of the venue: then not listed yet. An end that was told
    afterwards also empties the time from that end until it was told; nothing else that was seen after ``t`` changes an
    answer for a time after the first sight.
    """

    def __init__(self, rows: pd.DataFrame) -> None:
        """Take the rows; an instrument is read on its first use, so that a bad row stops only its instrument.

        Rows that do not fit the table are a ``SchemaError``.

        Args:
            rows: Rows of the table, in any order, with any versions and copies. They are not modified.
        """
        self._rows: dict[str, list[Mapping[Any, Any]]] = {}
        for row in _stored(rows).to_dict("records"):
            self._rows.setdefault(row["instrument_id"], []).append(row)
        self._timelines: dict[str, _Timeline] = {}

    def _timeline_of(self, instrument_id: str) -> _Timeline:
        timeline = self._timelines.get(instrument_id)
        if timeline is None:
            rows = self._rows.get(instrument_id)
            if rows is None:
                raise DataNotFoundError(f"there is no specification of {instrument_id}")
            timeline = self._timelines[instrument_id] = _timeline([_version(row) for row in rows])
        return timeline

    def at(self, instrument_id: str, t: datetime) -> SpecAt:
        """The specification in force at ``t``.

        Args:
            instrument_id: The instrument.
            t: A time with a zone.

        Returns:
            The specification, with the interval in which its values are the answer, and ``assumed``, True when no
            version seen by ``t`` says it. A ``t`` without a time zone, or an instrument with a row that cannot be
            read, is a ``SchemaError``.

        Raises:
            DataNotFoundError: An unknown instrument, one not listed yet at ``t``, or one that had ended.
        """
        moment = utc(t)
        timeline = self._timeline_of(instrument_id)
        found = timeline.answers[bisect_right(timeline.points, moment)]
        if found.spec is None:
            raise DataNotFoundError(f"{instrument_id} {found.gone} at {moment.isoformat()}")
        return SpecAt(found.spec, found.assumed)

    def only(self, instrument_id: str) -> InstrumentSpec:
        """The specification of an instrument that had the same values in one interval.

        A life that had ended before it was first seen is an interval only when its values differ from the next one.

        Args:
            instrument_id: The instrument.

        Returns:
            Its specification. An unknown instrument, or one that was never in force, is a ``DataNotFoundError``.

        Raises:
            AmbiguousSpecError: More than one interval, so that a date is needed: use ``at``.
        """
        intervals = self._timeline_of(instrument_id).intervals
        if not intervals:
            raise DataNotFoundError(f"{instrument_id} was never in force")
        if len(intervals) > 1:
            raise AmbiguousSpecError(f"{instrument_id} has {len(intervals)} specifications; ask for one at a time")
        return intervals[0]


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
