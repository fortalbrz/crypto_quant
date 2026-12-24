"""What ``Specs`` answers for a time, against histories of which every snapshot is known.

The expected answers come from the snapshots themselves, never from ``changes`` or ``Specs``.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, replace
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Any

import pandas as pd
import pytest

from crypto_quant.errors import AmbiguousSpecError, DataNotFoundError
from crypto_quant.instruments import Specs, changes, to_rows
from crypto_quant.models import empty_frame
from tests.test_instruments import make_spec

D0 = datetime(2026, 1, 1, tzinfo=UTC)
DAY = timedelta(days=1)
HOUR = timedelta(hours=1)
SECOND = timedelta(seconds=1)
DAYS = 24
ONE_STORE = (45, 78)  # their histories hold every kind of event
TWO_STORES = (45,)
ID = make_spec().instrument_id


@dataclass(frozen=True)
class Snapshot:
    """What the venue said at ``s``: listing date ``f`` (or ``s`` itself when unknown), end ``e`` and a value."""

    s: datetime
    f: datetime
    e: datetime | None
    qty: int
    basis: str


def history(seed: int) -> list[Snapshot]:
    """What a venue says on each day of one instrument: a snapshot per day on which it lists it."""
    rng = random.Random(seed)  # ruff: ignore[suspicious-non-cryptographic-random-usage]
    basis = rng.choice(["venue", "venue", "venue", "first_seen"])
    listing = rng.randint(-30, 8)  # days from D0
    end: int | None = None
    qty = 1
    said = []
    for day in range(DAYS):
        ended = end is not None and end <= day
        chance = rng.random()
        if rng.random() < 0.15:
            qty = rng.randint(1, 3)
        if basis == "venue" and listing > day - 1 and end is None and chance < 0.3:  # announced: moved
            listing = max(day + rng.randint(-2, 8), 0 if listing >= 0 else listing)
        elif basis == "venue" and listing <= day and end is None and chance < 0.04:
            listing = day + rng.randint(1, 6)  # a date ahead although it trades: corrected, or an end that nobody saw
        elif not ended and listing <= day and chance < 0.1:
            end = day + rng.randint(1, 6)  # planned
        elif not ended and listing <= day and chance < 0.16:
            end = max(listing, day - rng.randint(0, 3))  # ended, told now or afterwards
        elif end is not None and not ended and chance < 0.3:
            end = None  # withdrawn
        elif ended and chance < 0.2:
            end = rng.choice([None, None, day + rng.randint(1, 8)])  # back, perhaps with a planned end
        elif ended and basis == "venue" and chance < 0.45:
            listing, end = day + rng.randint(1, 6), None  # relisted ahead
        if end is not None and end <= day - 10:
            continue  # no longer in the answer of the venue
        f = D0 + (listing if basis == "venue" else day) * DAY
        said.append(Snapshot(D0 + day * DAY, f, None if end is None else D0 + end * DAY, qty, basis))
    return said


def seen(said: list[Snapshot], seed: int, missed: float) -> list[Snapshot]:
    rng = random.Random(seed)  # ruff: ignore[suspicious-non-cryptographic-random-usage]
    return [x for x in said if rng.random() >= missed]


def rows_of(x: Snapshot, stamp: datetime) -> pd.DataFrame:
    spec = make_spec(qty_step=Decimal(x.qty), valid_from=x.f, valid_to=x.e)
    spec = replace(spec, fee_schedule=replace(spec.fee_schedule, read_on=date(2026, 1, 1) + (stamp - D0)))
    return to_rows([spec], source="synthetic:world", basis=x.basis, now=stamp)


def fed(stored: pd.DataFrame, x: Snapshot) -> pd.DataFrame:
    """The rows that a snapshot adds to ``stored``; the same snapshot an hour later adds nothing."""
    new = changes(stored, rows_of(x, x.s))
    assert changes(joined(stored, new), rows_of(x, x.s + HOUR)).empty, x
    return new


def joined(*frames: pd.DataFrame) -> pd.DataFrame:
    filled = [frame for frame in frames if not frame.empty]
    return pd.concat(filled, ignore_index=True) if filled else empty_frame("instruments")


def record(said: list[Snapshot]) -> pd.DataFrame:
    """A store fed day by day."""
    stored = empty_frame("instruments")
    for x in said:
        stored = joined(stored, fed(stored, x))
    return stored


def truth(said: list[Snapshot], t: datetime) -> tuple[int, bool] | None:
    """``(value, assumed)`` at ``t`` from all snapshots, or None when the instrument was not in force."""
    for x in said:  # an end told afterwards
        if x.e is not None and x.e <= t < x.s:
            return None
    before = [x for x in said if x.s <= t]
    if before:
        x, assumed = before[-1], False
        if x.f > t:
            return None
    else:
        known = [x for x in said if x.f <= t]
        if known:
            x, assumed = known[0], True
        else:
            x, assumed = min(said, key=lambda x: (x.f, x.s)), True
            if x.basis == "venue":
                return None
    return None if x.e is not None and x.e <= t else (x.qty, assumed)


def answer(specs: Specs, t: datetime) -> tuple[int, bool] | None:
    try:
        found = specs.at(ID, t)
    except DataNotFoundError:
        return None
    if not found.assumed:  # the interval that comes with the values holds the time that was asked
        assert found.spec.valid_from <= t, (t, found)
        assert found.spec.valid_to is None or t < found.spec.valid_to, (t, found)
    return int(found.spec.qty_step), found.assumed


def times(said: list[Snapshot]) -> list[datetime]:
    """At, just before and between the snapshots, and before and after all of them."""
    days = [D0 + day * DAY for day in range(-34, DAYS + 12)]
    return sorted({t for day in [*days, *(x.s for x in said)] for t in (day - SECOND, day, day + 12 * HOUR)})


def only_disagrees(specs: Specs, said: list[Snapshot]) -> list[tuple[str, int, str]]:
    """``only`` answers when ``at`` gives one set of values in one interval, and asks for a date when it gives more."""
    lives = set()
    # Answers change only at a time, a listing date or an end of a snapshot, so these meet every interval.
    changing = {t for x in said for t in (x.s, x.f, x.e) if t is not None}
    for t in (min(changing) - DAY, *changing):
        try:
            found = specs.at(ID, t).spec
        except DataNotFoundError:
            continue
        lives.add((found.qty_step, found.valid_from, found.valid_to))
    try:
        specs.only(ID)
        answered = "one"
    except DataNotFoundError:
        answered = "none"
    except AmbiguousSpecError:
        answered = "several"
    expected = ("none", "one", "several")[min(len(lives), 2)]
    return [] if answered == expected else [("only", len(lives), answered)]


def wrong(said: list[Snapshot], rows: pd.DataFrame, moments: list[datetime]) -> list[tuple[Any, ...]]:
    specs = Specs(rows)
    found = []
    for t in moments:
        got, expected = answer(specs, t), truth(said, t)
        if got != expected:
            found.append(((t - D0) / DAY, got, expected))
    return found + only_disagrees(specs, said)


def one_store(seed: int) -> list[tuple[Any, ...]]:
    said = seen(history(seed), seed + 1, missed=0.2)
    return wrong(said, record(said), times(said)) if said else []


def two_stores(seed: int) -> list[tuple[Any, ...]]:
    """Two recorders that see other days (the second an hour later), each comparing with the rows of both."""
    said = history(seed)
    first = seen(said, seed + 1, missed=0.4)
    second = [replace(x, s=x.s + HOUR) for x in seen(said, seed + 2, missed=0.4)]
    stores = [empty_frame("instruments"), empty_frame("instruments")]
    both = sorted([(x, 0) for x in first] + [(x, 1) for x in second], key=lambda pair: pair[0].s)
    for x, store in both:
        stores[store] = joined(stores[store], fed(joined(*stores), x))
    everything = [x for x, _ in both]
    if not everything:
        return []
    rows = joined(*stores).sample(frac=1, random_state=seed)
    return wrong(everything, rows, sorted({x.s.replace(hour=2) for x in everything}))


@pytest.mark.parametrize("seed", ONE_STORE)
def test_every_time_is_answered_from_what_was_seen(seed):
    assert one_store(seed) == []


@pytest.mark.parametrize("seed", TWO_STORES)
def test_two_stores_joined_answer_every_day_that_one_of_them_saw(seed):
    assert two_stores(seed) == []


# histories that were once answered wrongly


def venue(day: int, listing: int, qty: int = 1, end: int | None = None) -> Snapshot:
    return Snapshot(D0 + day * DAY, D0 + listing * DAY, None if end is None else D0 + end * DAY, qty, "venue")


@pytest.mark.parametrize(
    ("said", "day", "answered"),
    [
        ([venue(0, 9), venue(7, 5)], 6, None),
        ([venue(0, 9), venue(7, 5)], 7, (1, False)),
        ([venue(0, 5), venue(7, 9)], 6, (1, False)),
        ([venue(0, 5), venue(7, 9)], 8, None),
        ([venue(0, -10), venue(5, 20)], 2, (1, False)),
        ([venue(0, -10), venue(5, 20)], 5, None),
        ([venue(0, -10), venue(5, 20)], 20, (1, False)),
        ([venue(0, -10), venue(1, -10, qty=2), venue(5, 20, qty=2)], 4, (2, False)),
        ([venue(0, -10), venue(1, -10, qty=2), venue(5, 20, qty=2)], 6, None),
    ],
)
def test_a_listing_date_that_moves(said, day, answered):
    assert answer(Specs(record(said)), D0 + day * DAY) == answered


@pytest.mark.parametrize(
    "said",
    [
        [venue(0, -10), venue(3, -10, qty=2)],
        [venue(0, -10), venue(3, -10, end=3), venue(6, -10)],
    ],
    ids=["a changed row", "a row of a return"],
)
def test_a_row_that_starts_at_a_time_of_ours_is_no_moved_listing(said):
    stored = record(said)
    last = said[-1]
    assert changes(stored, rows_of(last, last.s + DAY)).empty


def test_stores_that_never_saw_each_other_miss_a_value_that_returns():
    """The documented limit: a store writes only what differs from the rows that it was given."""
    first, second = record([venue(0, -10), venue(10, -10)]), record([venue(5, -10, qty=2)])
    assert answer(Specs(joined(first, second)), D0 + 10 * DAY) == (2, False)
