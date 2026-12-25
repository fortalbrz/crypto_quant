"""Coverage: what was asked for and what came back, so that a hole is known and never looks like a zero."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta, timezone

import numpy as np
import pandas as pd
import pytest

from crypto_quant.coverage import Coverage, subtract
from crypto_quant.errors import SchemaError
from crypto_quant.models import Gap, GapReason, empty_frame
from crypto_quant.storage import Store

HOUR = timedelta(hours=1)
MINUTE = timedelta(minutes=1)
H0, H1, H2, H3, H4 = (datetime(2026, 1, 1, tzinfo=UTC) + n * HOUR for n in range(5))
T0 = datetime(2026, 6, 1, tzinfo=UTC)
T1 = T0 + HOUR
JAN, FEB, MAR, APR = (datetime(2026, n, 1, tzinfo=UTC) for n in range(1, 5))
COLUMNS = ["item", "venue", "scope", "start", "end", "reason", "detail", "retrieved_at"]


@pytest.fixture
def store(tmp_path):
    return Store(tmp_path / "store")


@pytest.fixture
def coverage(store):
    return Coverage(store)


def records(frame):
    return [(g.start, g.end, g.reason, g.detail) for g in frame.itertuples()]


def mark(coverage, interval, *, now=T0, scope="AAA", item="trades", venue="v"):
    coverage.mark(item, venue, scope, interval, rows=1, bytes=1, now=now)


def gap(coverage, *gaps, now=T0, scope="AAA", item="trades", venue="v"):
    coverage.mark_gaps(item, venue, scope, gaps, now=now)


# --- subtract ---


def test_subtract():
    assert subtract((0, 10), [(2, 4), (3, 5), (8, 12)]) == ((0, 2), (5, 8))
    assert subtract((0, 10), []) == ((0, 10),)
    assert subtract((0, 10), [(-1, 11)]) == ()


@pytest.mark.parametrize(
    ("whole", "parts", "left"),
    [
        ((0, 10), [(8, 9), (1, 2), (1, 1), (5, 5), (20, 30), (-9, -1)], ((0, 1), (2, 8), (9, 10))),
        ((0, 10), [(0, 5), (5, 10)], ()),
        ((3, 3), [], ((3, 3),)),
        ((3, 3), [(3, 4)], ()),
        ((3, 3), [(2, 3), (3, 3), (4, 5)], ((3, 3),)),
    ],
    ids=["any order, empty, outside", "touching", "instant", "instant held", "instant touched"],
)
def test_subtract_cases(whole, parts, left):
    assert subtract(whole, iter(parts)) == left


def test_subtract_stamps_gives_utc():
    zone = timezone(timedelta(hours=2))
    ((start, end),) = subtract((H0.astimezone(zone), H2), [(H1, H3)])
    assert (start, end) == (H0, H1)
    assert start.tzinfo is UTC


@pytest.mark.parametrize(
    ("whole", "parts"),
    [
        ((10, 0), []),
        ((0, 10), [(5, 4)]),
        ((H0.replace(tzinfo=None), H1), []),
        ((H0, H1), [(H0, H1.replace(tzinfo=None))]),
        ((H1, H0), []),
    ],
    ids=["reversed whole", "reversed part", "naive whole", "naive part", "reversed stamps"],
)
def test_subtract_refuses(whole, parts):
    with pytest.raises(SchemaError):
        subtract(whole, parts)


# --- missing and gaps ---


def test_a_gap_that_was_filled_later_is_no_gap(coverage):
    coverage.mark_gaps("trades", "v", "AAA", [Gap(H0, H4, "error")], now=T0)
    coverage.mark("trades", "v", "AAA", (H0, H3), rows=5, bytes=9, now=T1)
    assert [(g.start, g.end, g.reason) for g in coverage.gaps().itertuples()] == [(H3, H4, "error")]


def test_done_wins_over_a_later_gap(coverage):
    mark(coverage, (H1, H2), now=T0)
    gap(coverage, Gap(H0, H3, "error"), now=T1)
    assert [(g.start, g.end) for g in coverage.gaps().itertuples()] == [(H0, H1), (H2, H3)]


def test_missing_ignores_other_scopes(coverage):
    coverage.mark("trades", "v", "AAA", (H0, H2), rows=1, bytes=1, now=T0)
    assert coverage.missing("trades", "v", "AAA", (H0, H4)) == ((H2, H4),)
    assert coverage.missing("trades", "v", "BBB", (H0, H4)) == ((H0, H4),)
    assert coverage.missing("trades", "w", "AAA", (H0, H4)) == ((H0, H4),)
    assert coverage.missing("bars", "v", "AAA", (H0, H4)) == ((H0, H4),)


def test_a_gap_is_missing_and_does_not_move_the_last_end(coverage):
    coverage.mark_gaps("trades", "v", "AAA", [Gap(H0, H4, "error")], now=T0)
    assert coverage.missing("trades", "v", "AAA", (H0, H4)) == ((H0, H4),)
    assert coverage.last_end("trades", "v", "AAA") is None


def test_two_gaps_of_one_interval_are_one_row_with_both_reasons(coverage):
    coverage.mark_gaps("trades", "v", "AAA", [Gap(H0, H1, "error", "x"), Gap(H0, H1, "geo", "y")], now=T0)
    (row,) = coverage.gaps().itertuples()
    assert row.reason == "error"
    assert row.detail == "error: x; geo: y"


def test_a_gap_without_a_detail_lists_its_reason(coverage):
    gap(coverage, Gap(H0, H1, "empty"), Gap(H0, H1, "geo", "y"))
    assert records(coverage.gaps()) == [(H0, H1, "empty", "empty; geo: y")]


def test_zero_rows_can_be_done(coverage):  # the venue answered: nothing was traded
    coverage.mark("trades", "v", "AAA", (H0, H1), rows=0, bytes=0, now=T0)
    assert coverage.missing("trades", "v", "AAA", (H0, H1)) == ()


def test_the_latest_gap_gives_the_reason_of_a_stretch(coverage):
    gap(coverage, Gap(H1, H3, "geo", "new"), now=T1)
    gap(coverage, Gap(H0, H4, "error", "old"), now=T0)
    assert records(coverage.gaps()) == [
        (H0, H1, "error", "error: old"),
        (H1, H3, "geo", "geo: new"),
        (H3, H4, "error", "error: old"),
    ]


def test_gaps_of_one_time_are_ordered_by_reason_and_detail(coverage):
    gap(coverage, Gap(H0, H2, "geo"), Gap(H1, H3, "error"))
    assert records(coverage.gaps()) == [(H0, H1, "geo", "geo"), (H1, H3, "error", "error")]


def test_rows_of_other_times_are_not_joined(coverage):
    gap(coverage, Gap(H0, H1, "error"), now=T0)
    gap(coverage, Gap(H1, H2, "error"), now=T1)
    gap(coverage, Gap(H2, H3, "error", "x"), now=T1)
    assert [(g.start, g.end) for g in coverage.gaps().itertuples()] == [(H0, H1), (H1, H2), (H2, H3)]


@pytest.mark.parametrize("item", [None, "trades"])
def test_gaps_has_its_columns_and_types_without_and_with_rows(coverage, item):
    kinds = empty_frame("coverage")[COLUMNS].dtypes
    empty = coverage.gaps(item)
    gap(coverage, Gap(H0, H1, "error"), scope="BBB")
    gap(coverage, Gap(H1, H2, "error"), Gap(H0, H0, "error"))
    gap(coverage, Gap(H0, H1, "error"), item="bars")
    found = coverage.gaps(item)
    for frame in (empty, found):
        assert frame.columns.tolist() == COLUMNS
        pd.testing.assert_series_equal(frame.dtypes, kinds)
    assert len(empty) == 0
    assert found.index.tolist() == list(range(len(found)))
    keys = [(g.item, g.venue, g.scope, g.start) for g in found.itertuples()]
    assert keys == sorted(keys)
    assert len(keys) == (3 if item else 4)
    assert set(found["item"]) == ({"trades"} if item else {"trades", "bars"})


@pytest.mark.parametrize(
    ("done", "left"),
    [
        ((H0, H2), []),
        ((H1, H2), []),
        ((H0, H1), [(H1, H1)]),
        ((H2, H3), [(H1, H1)]),
    ],
    ids=["holds it", "starts at it", "ends at it", "elsewhere"],
)
def test_an_instant_gap_vanishes_only_when_done_holds_it(coverage, done, left):
    gap(coverage, Gap(H1, H1, "missed"))
    mark(coverage, done, now=T1)
    assert [(g.start, g.end) for g in coverage.gaps().itertuples()] == left


def test_an_instant_gap_keeps_its_own_row_beside_a_longer_one(coverage):
    gap(coverage, Gap(H0, H2, "error"), Gap(H1, H1, "missed"), Gap(H2, H2, "error"))
    gap(coverage, Gap(H1, H1, "geo"), now=T1)
    assert [(g.start, g.end, g.reason) for g in coverage.gaps().itertuples()] == [
        (H0, H2, "error"),
        (H1, H1, "geo"),
        (H2, H2, "error"),
    ]


@pytest.mark.parametrize(
    ("done", "left"),
    [((H1, H2), ()), ((H0, H1), ((H1, H1),)), ((FEB, MAR), ((H1, H1),))],
    ids=["starts at it", "ends at it", "elsewhere"],
)
def test_missing_of_an_instant(coverage, done, left):
    mark(coverage, done)
    assert coverage.missing("trades", "v", "AAA", (H1, H1)) == left


def test_missing_of_an_instant_at_the_start_of_a_month(coverage):
    mark(coverage, (FEB, FEB + HOUR))
    assert coverage.missing("trades", "v", "AAA", (FEB, FEB)) == ()


def test_gaps_of_extra_and_own_stores_count_alike(tmp_path, coverage):
    other = Coverage(Store(tmp_path / "copy"))
    mark(other, (H0, H1))
    gap(other, Gap(H1, H3, "error"))
    both = Coverage(Store(tmp_path / "store", [tmp_path / "copy"]))
    mark(both, (H2, H3))
    assert both.missing("trades", "v", "AAA", (H0, H3)) == ((H1, H2),)
    assert [(g.start, g.end) for g in both.gaps().itertuples()] == [(H1, H2)]
    assert both.last_end("trades", "v", "AAA") == H3


# --- months ---


def stored(store):
    return store.read("coverage").sort_values("start", ignore_index=True)


def test_a_row_is_split_at_the_edges_of_months(store, coverage):
    coverage.mark("trades", "v", "AAA", (JAN + HOUR, MAR + HOUR), rows=7, bytes=9, now=T0)
    rows = stored(store)
    assert list(zip(rows["start"], rows["end"], strict=True)) == [(JAN + HOUR, FEB), (FEB, MAR), (MAR, MAR + HOUR)]
    assert rows["rows"].tolist() == [7, pd.NA, pd.NA]
    assert rows["bytes"].tolist() == [9, pd.NA, pd.NA]


def test_an_end_at_the_edge_of_a_month_makes_no_empty_piece(store, coverage):
    mark(coverage, (JAN, FEB))
    last = datetime(9999, 12, 1, tzinfo=UTC)
    mark(coverage, (last - HOUR, last + HOUR))
    assert stored(store)["start"].tolist() == [JAN, last - HOUR, last]


def test_one_call_is_one_append_and_gaps_join_the_pieces(store, coverage, monkeypatch):
    calls = []
    real = store.append
    monkeypatch.setattr(store, "append", lambda table, frame: calls.append(table) or real(table, frame))
    gap(coverage, Gap(JAN + HOUR, APR - HOUR, "error", "x"), Gap(APR, APR + HOUR, "geo"))
    assert calls == ["coverage"]
    assert len(stored(store)) == 4
    assert records(coverage.gaps()) == [
        (JAN + HOUR, APR - HOUR, "error", "error: x"),
        (APR, APR + HOUR, "geo", "geo"),
    ]


def test_gaps_that_share_a_piece_of_a_month_are_one_row_there(coverage):
    gap(coverage, Gap(JAN + HOUR, FEB + HOUR, "error", "x"), Gap(FEB, FEB + HOUR, "geo", "y"))
    assert records(coverage.gaps()) == [
        (JAN + HOUR, FEB, "error", "error: x"),
        (FEB, FEB + HOUR, "error", "error: x; geo: y"),
    ]


def test_missing_reads_only_the_months_of_its_interval(store, coverage):
    for month in (JAN, FEB, MAR):
        mark(coverage, (month, month + HOUR))
    files = sorted((store.root / "coverage").rglob("*.parquet"))
    for path in (files[0], files[2]):
        path.write_bytes(b"damaged")
    assert coverage.missing("trades", "v", "AAA", (FEB + HOUR, MAR)) == ((FEB + HOUR, MAR),)
    assert coverage.missing("trades", "v", "AAA", (FEB, FEB + HOUR)) == ()
    assert store.unreadable() == ()


# --- the last end ---


def test_last_end(coverage):
    assert coverage.last_end("trades", "v", "AAA") is None
    mark(coverage, (MAR, MAR + HOUR))
    mark(coverage, (JAN, JAN + HOUR), now=T1)
    gap(coverage, Gap(APR, APR + HOUR, "error"))
    mark(coverage, (APR, APR + HOUR), scope="BBB")
    mark(coverage, (APR, APR + HOUR), venue="w")
    mark(coverage, (APR, APR + HOUR), item="bars")
    assert coverage.last_end("trades", "v", "AAA") == MAR + HOUR


def test_last_end_looks_from_the_month_of_since(coverage):
    mark(coverage, (FEB, FEB + HOUR))
    assert coverage.last_end("trades", "v", "AAA", since=FEB + 9 * HOUR) == FEB + HOUR
    assert coverage.last_end("trades", "v", "AAA", since=MAR) is None


# --- refusals ---


@pytest.mark.parametrize(
    ("interval", "rows", "size", "now"),
    [
        ((H0.replace(tzinfo=None), H1), 1, 1, T0),
        ((H1, H0), 1, 1, T0),
        ((H0, H0), 1, 1, T0),
        ((H0, H1), -1, 1, T0),
        ((H0, H1), 1, -1, T0),
        ((H0, H1), 1, 1, T0.replace(tzinfo=None)),
    ],
    ids=["naive", "reversed", "no length", "rows", "bytes", "naive now"],
)
def test_mark_refuses(store, coverage, interval, rows, size, now):
    with pytest.raises(SchemaError):
        coverage.mark("trades", "v", "AAA", interval, rows=rows, bytes=size, now=now)
    assert not store.root.exists()


def test_the_other_methods_refuse(store, coverage):
    naive = H0.replace(tzinfo=None)
    calls = [
        lambda: coverage.mark_gaps("trades", "v", "AAA", [Gap(H0, H1, "error")], now=naive),
        lambda: coverage.mark_gaps("trades", "v", "AAA", [], now=naive),
        lambda: coverage.mark_gaps("trades", "CON", "AAA", [Gap(H0, H1, "error")], now=T0),
        lambda: coverage.missing("trades", "v", "AAA", (H1, H0)),
        lambda: coverage.missing("trades", "v", "AAA", (naive, H1)),
        lambda: coverage.last_end("trades", "v", "AAA", since=naive),
    ]
    for call in calls:
        with pytest.raises(SchemaError):
            call()
    assert not store.root.exists()


def test_mark_gaps_without_a_gap_writes_nothing(store, coverage):
    coverage.mark_gaps("trades", "v", "AAA", iter(()), now=T0)
    assert not store.root.exists()


# --- against a slow and simple oracle ---

BASE = FEB - 120 * MINUTE  # the minutes straddle the edge of a month
SPAN = 240
REASONS: tuple[GapReason, ...] = ("error", "geo")
KEYS = [(item, venue, scope) for item in ("a", "b") for venue in ("v", "w") for scope in ("x", "y")]


def at(minute):
    return BASE + int(minute) * MINUTE


def runs(minutes, value):
    """``(start, end, value)`` of the consecutive minutes with one value that is not None."""
    found = []
    for minute in minutes:
        held = value(minute)
        if held is None:
            continue
        if found and found[-1][1] == minute and found[-1][2] == held:
            found[-1][1] = minute + 1
        else:
            found.append([minute, minute + 1, held])
    return found


@pytest.mark.parametrize("seed", range(8))
def test_subtract_against_an_oracle(seed):
    rng = np.random.default_rng(seed)
    for _ in range(500):
        start, end = sorted(rng.integers(0, 30, 2).tolist())
        parts = [tuple(sorted(rng.integers(-5, 35, 2).tolist())) for _ in range(rng.integers(0, 8))]
        held = {m for a, b in parts for m in range(a, b)}
        if start == end:
            expected = () if start in held else ((start, start),)
        else:
            expected = tuple(
                (a, b) for a, b, _ in runs(range(start, end), lambda m, held=held: None if m in held else True)
            )
        assert subtract((start, end), parts) == expected, (start, end, parts)


@pytest.mark.parametrize("seed", range(6))
def test_coverage_against_an_oracle(coverage, seed):
    rng = np.random.default_rng(seed)
    done = {key: set() for key in KEYS}
    gaps = {key: [] for key in KEYS}  # (start, end, (now, reason, detail))
    for number in rng.permutation(60).tolist():  # the order of the calls is not that of their times
        key = KEYS[rng.integers(len(KEYS) if seed % 2 else 2)]
        now = T0 + number * MINUTE
        start = int(rng.integers(0, SPAN))
        end = start + int(rng.integers(0, 90))
        if rng.random() < 0.4:
            end += start == end
            coverage.mark(*key, (at(start), at(end)), rows=1, bytes=1, now=now)
            done[key].update(range(start, end))
        else:
            if rng.random() < 0.2:
                end = start
            reason, detail = REASONS[rng.integers(2)], str(rng.choice(["", "p"]))
            coverage.mark_gaps(*key, [Gap(at(start), at(end), reason, detail)], now=now)
            gaps[key].append((start, end, (now, reason, f"{reason}: {detail}" if detail else reason)))

    expected = []
    for key in sorted(KEYS):

        def winner(minute, key=key):
            held = [row for start, end, row in gaps[key] if start <= minute < end]
            return None if minute in done[key] or not held else max(held)

        found = [(at(a), at(b), row) for a, b, row in runs(range(SPAN + 100), winner)]
        instants = sorted({start for start, end, _ in gaps[key] if start == end and start not in done[key]})
        found += [(at(t), at(t), max(row for a, b, row in gaps[key] if a == b == t)) for t in instants]
        expected += [(*key, a, b, row[1], row[2], row[0]) for a, b, row in sorted(found)]
    assert [tuple(row) for row in coverage.gaps().itertuples(index=False)] == expected

    for _ in range(40):
        key = KEYS[rng.integers(len(KEYS))]
        start = int(rng.integers(0, SPAN))
        end = start + int(rng.integers(0, 120)) * int(rng.random() < 0.8)
        if start == end:
            left = () if start in done[key] else ((at(start), at(start)),)
        else:
            left = tuple(
                (at(a), at(b))
                for a, b, _ in runs(range(start, end), lambda m, key=key: None if m in done[key] else True)
            )
        assert coverage.missing(*key, (at(start), at(end))) == left, (key, start, end)
