"""What ``Specs`` answers for a time, against histories of which every snapshot is known.

The expected answers come from the snapshots themselves, never from ``changes`` or ``Specs``.
"""

from __future__ import annotations

import itertools
import random
from dataclasses import dataclass, replace
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Any

import pandas as pd
import pytest

from crypto_quant.errors import DataNotFoundError
from crypto_quant.instruments import Specs, changes, to_rows
from crypto_quant.models import empty_frame
from tests.test_instruments import make_spec

D0 = datetime(2026, 1, 1, tzinfo=UTC)
DAY = timedelta(days=1)
HOUR = timedelta(hours=1)
SECOND = timedelta(seconds=1)
DAYS = 24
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
        if basis == "venue" and listing > day - 1 and end is None and chance < 0.2:  # announced: moved
            listing = max(day + rng.randint(-2, 8), 0 if listing >= 0 else listing)
        elif not ended and listing <= day and chance < 0.06:
            end = day + rng.randint(1, 6)  # planned
        elif not ended and listing <= day and chance < 0.12:
            end = max(listing, day - rng.randint(0, 3))  # ended, told now or afterwards
        elif end is not None and not ended and chance < 0.25:
            end = None  # withdrawn
        elif ended and chance < 0.15:
            end = rng.choice([None, None, day + rng.randint(1, 8)])  # back, perhaps with a planned end
        elif ended and basis == "venue" and chance < 0.25:
            listing, end = day + rng.randint(1, 6), None  # relisted ahead
        if ended and end == day - 10:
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


def record(said: list[Snapshot]) -> pd.DataFrame:
    """A store fed day by day; a snapshot taken again an hour later adds nothing."""
    stored = empty_frame("instruments")
    for x in said:
        new = changes(stored, rows_of(x, x.s))
        if not new.empty:
            stored = new if stored.empty else pd.concat([stored, new], ignore_index=True)
        assert changes(stored, rows_of(x, x.s + HOUR)).empty, x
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


def explanation(said: list[Snapshot], t: datetime, got: tuple[int, bool] | None) -> str | None:
    """The cases in which the rules of the reader and the writer give another answer than the snapshots."""
    before = [x for x in said if x.s <= t]
    if before and before[-1].f > t and got is not None and got[1]:
        return "a listing moved earlier is told after it: assumed to be listed, against what was seen at t"
    for old, new in itertools.pairwise(said):
        ended = old.e is not None and old.e <= new.s
        if got is None and not ended and new.basis == "venue" and new.f > new.s and old.f <= t < new.s:
            if old.f > old.s:  # the old date had not come when it was last seen
                return "a listing delayed, told after the old date: not listed, although t was seen with the old date"
            return "a listed instrument gets a listing date ahead: its past is emptied as if it had been delayed"
    traded = any(x.f <= x.s for x in before)
    if traded and before[-1].f > t and got is not None and not got[1]:
        return "a listed instrument gets a listing date ahead after a change: the stored date is not of the venue"
    return None


def wrong(said: list[Snapshot], rows: pd.DataFrame, moments: list[datetime]) -> list[tuple[float, Any, Any]]:
    specs = Specs(rows)
    found = []
    for t in moments:
        got, expected = answer(specs, t), truth(said, t)
        if got != expected and explanation(said, t, got) is None:
            found.append(((t - D0) / DAY, got, expected))
    return found


@pytest.mark.parametrize("seed", range(40))
def test_every_time_is_answered_from_what_was_seen(seed):
    said = seen(history(seed), seed + 1, missed=0.2)
    if said:
        assert wrong(said, record(said), times(said)) == [], said


def two_stores(seed: int) -> tuple[list[list[Snapshot]], pd.DataFrame]:
    """Two stores that see other days of one history (the second an hour later): what each saw, their rows joined."""
    said = history(seed)
    first = seen(said, seed + 1, missed=0.4)
    second = [replace(x, s=x.s + HOUR) for x in seen(said, seed + 2, missed=0.4)]
    rows = [record(part) for part in (first, second) if part]
    both = sorted([*first, *second], key=lambda x: x.s)
    return [both, first, second], pd.concat(rows, ignore_index=True).sample(frac=1, random_state=seed)


def wrong_days(parts: list[list[Snapshot]], rows: pd.DataFrame) -> list[tuple[float, Any, Any]]:
    """The days seen by a store that the joined rows answer wrongly, without the reported cases."""
    said, specs, wrote = parts[0], Specs(rows), set(rows.retrieved_at)
    found = []
    for t in sorted({x.s.replace(hour=2) for x in said}):
        got, expected = answer(specs, t), truth(said, t)
        silent = [x for x in said if x.s <= t][-1].s not in wrote  # a store that saw no change wrote no row
        if got != expected and not silent and not any(explanation(part, t, got) for part in parts):
            found.append(((t - D0) / DAY, got, expected))
    return found


@pytest.mark.parametrize("seed", range(15))
def test_two_stores_joined_answer_every_day_that_one_of_them_saw(seed):
    parts, rows = two_stores(seed)
    assert wrong_days(parts, rows) == [], parts[0]


# Where the rules of the reader and the writer give another answer than what was seen. Each is reported, not bent.


def expect(snapshots: list[Snapshot], day: int, answered: tuple[int, bool] | None) -> None:
    assert answer(Specs(record(snapshots)), D0 + day * DAY) == answered


def venue(day: int, listing: int, qty: int = 1, end: int | None = None) -> Snapshot:
    return Snapshot(D0 + day * DAY, D0 + listing * DAY, None if end is None else D0 + end * DAY, qty, "venue")


@pytest.mark.xfail(strict=True, reason="rule b: a listing moved earlier is assumed for a day seen as not listed")
def test_reported_a_listing_moved_earlier_and_told_after_it():
    expect([venue(0, 9), venue(7, 5)], 6, None)


@pytest.mark.xfail(strict=True, reason="writer rule 3 and rule e: a delay told after the old date empties a seen day")
def test_reported_a_delayed_listing_told_after_the_old_date():
    expect([venue(0, 5), venue(7, 9)], 6, (1, False))


@pytest.mark.xfail(strict=True, reason="writer rule 3: a relisting with an unseen end empties the whole past")
def test_reported_a_listed_instrument_with_a_listing_date_ahead():
    expect([venue(0, -10), venue(5, 20)], 2, (1, False))


@pytest.mark.xfail(strict=True, reason="writer rule 3: after a change the stored valid_from is not a date of the venue")
def test_reported_a_listing_date_ahead_after_a_change():
    expect([venue(0, -10), venue(1, -10, qty=2), venue(5, 20, qty=2)], 6, None)


@pytest.mark.xfail(strict=True, reason="a store writes only changes: joined stores miss a return to what one last saw")
def test_reported_two_stores_and_a_value_that_returns():
    first, second = record([venue(0, -10), venue(10, -10)]), record([venue(5, -10, qty=2)])
    joined = pd.concat([first, second], ignore_index=True)
    assert answer(Specs(joined), D0 + 10 * DAY) == (1, False)


@pytest.mark.xfail(
    strict=True, reason="joined stores: neither one recorded that the listing moved, so the old date stays"
)
def test_reported_two_stores_and_a_listing_that_moved():
    first, second = record([venue(0, 1)]), record([venue(1, 2)])
    joined = pd.concat([first, second], ignore_index=True)
    assert answer(Specs(joined), D0 + DAY + 2 * HOUR) is None
