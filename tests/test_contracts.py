"""The contract suite of data providers: each fault is caught by its check, and an odd but correct source passes."""

from __future__ import annotations

import re
import subprocess
import sys
from collections.abc import Mapping
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta, timezone
from types import MappingProxyType
from typing import Any

import pandas as pd
import pytest

from crypto_quant.errors import DataNotFoundError
from crypto_quant.instruments import Specs
from crypto_quant.licence import Licence
from crypto_quant.models import Batch, Gap, conform, empty_frame, utc
from crypto_quant.providers.base import Probe
from crypto_quant.providers.synthetic import SyntheticProvider, World
from crypto_quant.testing import Check, CheckResult, ContractFailure, data_checks, run_checks

D0 = datetime(2024, 1, 1, tzinfo=UTC)
DAY = timedelta(days=1)
HOUR = timedelta(hours=1)
CLOCK = D0 + 81 * DAY
NOW = datetime(2026, 12, 25, 12, tzinfo=UTC)  # of the check: the licence of the synthetic market is of that day

SNAPSHOTS = ("instruments", "venue_status")


class Fixed:
    def __init__(self, instant):
        self.instant = instant

    def now(self):
        return self.instant


class Ticking:
    """Moves at each call, as the clock of a machine does."""

    def __init__(self, instant):
        self.instant = instant

    def now(self):
        self.instant += timedelta(seconds=1)
        return self.instant


WORLD = World(20260101)
SYNTHETIC = SyntheticProvider(WORLD, Fixed(CLOCK))
SPECS = Specs(SYNTHETIC.instruments().frame)


def probe_of(name="perp:AAAUSDX", start=D0 + 8 * DAY, end=D0 + 12 * DAY, **other: Any) -> Probe:
    spec = SPECS.at(f"synthetic:{name}", D0 + 8 * DAY).spec
    values: dict[str, Any] = {
        "interval": "1h",
        "spec": spec,
        "asset_id": "AAA",
        "series_id": "USDX-USD",
        "open_interest_interval": HOUR,
    }
    return Probe(start, end, **{**values, **other})


PROBE = probe_of()


def names(source, probe=PROBE):
    return [check.name for check in data_checks(source, probe, now=NOW)]


def failures(source, probe=PROBE):
    return {r.name: r.detail for r in run_checks(data_checks(source, probe, now=NOW)) if not r.passed}


@pytest.mark.parametrize("check", data_checks(SYNTHETIC, PROBE, now=NOW), ids=lambda c: c.name)
def test_the_synthetic_provider_passes(check):
    check.run()


def test_the_checks_of_the_synthetic_provider():
    windowed = ("schema", "order_of_times", "inside_window", "split_equals_whole")
    ends = ("has_rows", "source_named", "empty_is_not_an_error", "naive_time_refused")
    stretches = ("bars", "funding", "open_interest")
    expected = [f"{t}.{c}" for t in stretches for c in (*windowed, "gap_is_reported", *ends)]
    expected += [f"{t}.{c}" for t in ("trades", "series") for c in (*windowed, *ends)]
    expected += [f"{t}.as_asked" for t in (*stretches, "trades", "series")]
    snapshot = ("schema", "order_of_times", "has_rows", "gap_is_reported", "source_named")
    expected += [f"{t}.{c}" for t in ("instruments", "option_quotes", "venue_status") for c in snapshot]
    assert sorted(names(SYNTHETIC)) == sorted([*expected, "source.licence_record"])


def test_the_probed_chain_is_not_empty():
    assert len(SYNTHETIC.option_chain("AAA").frame) == 2 * 9 * 2  # two expiries still alive


# Faults: each wraps the synthetic provider and is caught by one check.


def rows_changed(batch: Batch, change) -> Batch:
    if batch.frame.empty:
        return batch
    return replace(batch, frame=change(batch.frame.copy()))


def bars_fault(change):
    """A provider whose bars are changed by ``change(frame, start, end)``."""

    class Faulty(SyntheticProvider):
        def bars(self, spec, price_type, interval, start, end):
            batch = super().bars(spec, price_type, interval, start, end)
            return rows_changed(batch, lambda frame: change(frame, start, end))

    return lambda source: Faulty(source.world, source.clock)


def naive_stamp(frame, start, end):
    frame["period_end"] = frame["period_end"].dt.tz_localize(None)
    return frame


def too_early(frame, start, end):
    frame["available_at"] = frame["period_end"] - timedelta(seconds=1)
    return frame


def one_row_outside(frame, start, end):
    extra = frame.iloc[[-1]].copy()
    extra["period_start"] = utc(end) + HOUR
    return pd.concat([frame, extra], ignore_index=True)


def page_boundary_lost(frame, start, end):
    return frame if start == PROBE.start else frame.iloc[1:]


def silent_hole(frame, start, end):
    return frame[frame["period_start"] != D0 + 9 * DAY]


def unknown_source(frame, start, end):
    frame["source"] = "synthetic:other"
    return frame


def seen_after_retrieved(frame, start, end):
    frame["pit"] = "seen"
    frame["available_at"] = frame["retrieved_at"] + timedelta(seconds=1)
    return frame


class Future(SyntheticProvider):
    licences = MappingProxyType({"world": replace(SyntheticProvider.licences["world"], read_on=date(2999, 1, 1))})


class RaisesBeforeListing(SyntheticProvider):
    def bars(self, spec, price_type, interval, start, end):
        if end <= D0:
            raise DataNotFoundError("nothing there")
        return super().bars(spec, price_type, interval, start, end)


class AcceptsNaive(SyntheticProvider):
    def bars(self, spec, price_type, interval, start, end):
        start, end = (t.replace(tzinfo=t.tzinfo or UTC) for t in (start, end))
        return super().bars(spec, price_type, interval, start, end)


class SilentFunding(SyntheticProvider):
    def funding(self, spec, start, end):
        batch = super().funding(spec, start, end)
        return rows_changed(batch, lambda frame: frame.drop(index=frame.index[len(frame) // 2]))


class SilentOpenInterest(SyntheticProvider):
    def open_interest(self, spec, start, end):
        return replace(super().open_interest(spec, start, end), gaps=())


class SilentChain(SyntheticProvider):
    def option_chain(self, asset_id):
        return Batch(empty_frame("option_quotes"))


class LosesGaps(SyntheticProvider):
    def trades(self, scope, start, end):
        batch = super().trades(scope, start, end)
        return batch if start == PROBE.start else replace(batch, gaps=())


def of(kind):
    return lambda source: kind(source.world, source.clock)


FAULTS = [
    (bars_fault(naive_stamp), "bars.schema"),
    (bars_fault(too_early), "bars.order_of_times"),
    (bars_fault(one_row_outside), "bars.inside_window"),
    (bars_fault(page_boundary_lost), "bars.split_equals_whole"),
    (bars_fault(silent_hole), "bars.gap_is_reported"),
    (bars_fault(unknown_source), "bars.source_named"),
    (of(Future), "source.licence_record"),
    (of(RaisesBeforeListing), "bars.empty_is_not_an_error"),
    (of(AcceptsNaive), "bars.naive_time_refused"),
    (of(SilentFunding), "funding.gap_is_reported"),
    (of(SilentOpenInterest), "open_interest.gap_is_reported"),
    (of(SilentChain), "option_quotes.gap_is_reported"),
    (of(LosesGaps), "trades.split_equals_whole"),
    (bars_fault(seen_after_retrieved), "bars.order_of_times"),
]


@pytest.mark.parametrize(("fault", "caught_by"), FAULTS, ids=[caught for _, caught in FAULTS])
def test_each_fault_is_caught_by_its_check(fault, caught_by):
    source = fault(SYNTHETIC)
    assert names(source) == names(SYNTHETIC)  # the fault leaves no check out
    failed = failures(source)
    assert caught_by in failed
    assert "expected" in failed[caught_by]


def test_a_failure_says_what_was_asked_found_and_expected():
    detail = failures(of(SilentFunding)(SYNTHETIC))["funding.gap_is_reported"]
    for part in ("asked funding(synthetic:perp:AAAUSDX, 2024-01-09", "found", "expected"):
        assert part in detail


def test_a_failure_shows_only_a_few_rows():
    detail = failures(bars_fault(too_early)(SYNTHETIC))["bars.order_of_times"]
    assert "in 93 rows" in detail
    assert len(detail.splitlines()) <= 6


# Correct providers that look odd.


class SeenWhenAsked(SyntheticProvider):
    """Funding recorded live: known when it was fetched, which is another instant at each call."""

    def funding(self, spec, start, end):
        batch = super().funding(spec, start, end)
        return rows_changed(batch, lambda f: f.assign(pit="seen", available_at=f["retrieved_at"]))


class FundingOnly:
    name = "synthetic"
    licences = SyntheticProvider.licences

    def funding(self, spec, start, end):
        return SYNTHETIC.funding(spec, start, end)


def the_first_block_trade_plus_an_hour():
    assert PROBE.spec is not None
    trades = SYNTHETIC.trades(PROBE.spec, PROBE.start, PROBE.end).frame
    return trades.loc[trades["is_block"], "period_end"].iloc[0].to_pydatetime() + HOUR


ODD = {
    "a clock that moves": (SyntheticProvider(WORLD, Ticking(CLOCK)), PROBE),
    "rows seen at each call": (SeenWhenAsked(WORLD, Ticking(CLOCK)), PROBE),
    "funding from 8 h to 4 h": (SYNTHETIC, probe_of("perp:BBBUSDX", D0 + 29 * DAY, D0 + 32 * DAY)),
    "a block trade an hour old": (SyntheticProvider(WORLD, Fixed(the_first_block_trade_plus_an_hour())), PROBE),
    "no gap at all": (SYNTHETIC, probe_of(start=D0 + 12 * DAY, end=D0 + 16 * DAY)),
    "one protocol": (FundingOnly(), PROBE),
    "across the listing": (SYNTHETIC, probe_of(start=D0 - DAY, end=D0 + 2 * DAY)),
    "across the clock": (SYNTHETIC, probe_of(start=CLOCK - 2 * DAY, end=CLOCK + 2 * DAY)),
    "a funding interval that runs": (
        SyntheticProvider(WORLD, Fixed(D0 + 20 * DAY + 20 * HOUR)),
        probe_of(start=D0 + 19 * DAY, end=D0 + 21 * DAY + HOUR),
    ),
    "an ended instrument": (SYNTHETIC, probe_of("perp:CCCUSDX", D0 + 59 * DAY, D0 + 62 * DAY)),
    "edges off the hour": (SYNTHETIC, probe_of(start=D0 + 8 * DAY + HOUR / 2, end=D0 + 9 * DAY + HOUR / 3)),
    "a spot": (SYNTHETIC, probe_of("spot:AAAUSDX")),
}


@pytest.mark.parametrize("name", ODD)
def test_correct_providers_that_look_odd_pass(name):
    source, probe = ODD[name]
    assert failures(source, probe) == {}


def test_a_window_without_a_funding_stamp_misses_no_row():
    probe = probe_of(start=D0 + 8 * DAY + HOUR, end=D0 + 8 * DAY + 5 * HOUR)
    assert set(failures(SYNTHETIC, probe)) == {"funding.has_rows"}


def test_a_running_funding_interval_needs_no_gap_but_the_next_does():
    class NoGaps(SyntheticProvider):
        def funding(self, spec, start, end):
            return replace(super().funding(spec, start, end), gaps=())

    source = NoGaps(WORLD, Fixed(D0 + 20 * DAY + 20 * HOUR))
    running = probe_of(start=D0 + 19 * DAY, end=D0 + 21 * DAY + HOUR)
    assert "funding.gap_is_reported" not in failures(source, running)
    assert "funding.gap_is_reported" in failures(source, replace(running, end=D0 + 22 * DAY))


@pytest.mark.parametrize(
    ("spec", "asset", "series", "oi", "left_out"),
    [
        (None, "AAA", "USDX-USD", HOUR, ("bars", "funding", "open_interest")),
        (PROBE.spec, None, "USDX-USD", HOUR, ("option_quotes",)),
        (PROBE.spec, "AAA", None, HOUR, ("series",)),
    ],
)
def test_what_the_probe_does_not_have_is_left_out(spec, asset, series, oi, left_out):
    probe = replace(PROBE, spec=spec, asset_id=asset, series_id=series, open_interest_interval=oi)
    found = names(SYNTHETIC, probe)
    assert {name.split(".")[0] for name in names(SYNTHETIC)} - {name.split(".")[0] for name in found} == set(left_out)
    assert failures(SYNTHETIC, probe) == {}


def test_without_an_interval_of_open_interest_its_gaps_are_not_checked():
    found = names(SYNTHETIC, replace(PROBE, open_interest_interval=None))
    assert set(names(SYNTHETIC)) - set(found) == {"open_interest.gap_is_reported"}


# Protocols that the synthetic market does not have.


def hours(start, end, step=HOUR):
    """The stamps of ``step`` in [start, end) that the world has, and the gaps of the rest."""
    low, high = utc(start), utc(end)
    stamp = D0 + max((low - D0) // step, 0) * step
    found = []
    while stamp < min(high, CLOCK):
        if stamp >= low:
            found.append(stamp)
        stamp += step
    pieces = ((low, min(high, D0)), (max(low, CLOCK), high))
    return found, tuple(Gap(a, b, "empty") for a, b in pieces if a < b)


def made(table, rows, gaps=()) -> Batch:
    if not rows:
        return Batch(empty_frame(table), gaps)
    common = {"venue": "synthetic", "source": "synthetic:world", "pit": "rule", "retrieved_at": CLOCK}
    frame = pd.DataFrame([{**common, "first_seen_at": CLOCK, **row} for row in rows])
    empty = empty_frame(table)
    frame = frame.reindex(columns=list(empty.columns))
    return Batch(conform(table, frame), gaps)


class Everything(SyntheticProvider):
    def asset_daily(self, asset_id, start, end):
        stamps, gaps = hours(start, end, DAY)
        rows = [{"asset_id": asset_id, "period_end": t, "available_at": t, "price_usd": 1.0} for t in stamps]
        return made("asset_daily", rows, gaps)

    def book(self, spec, depth):
        row = {"instrument_id": spec.instrument_id, "period_end": CLOCK, "available_at": CLOCK, "pit": "seen"}
        rows = [{**row, "side": side, "level": 0, "price": 1.0, "size_base": 1.0} for side in ("bid", "ask")]
        return made("book_snapshots", rows)

    def book_history(self, spec, depth, start, end):
        stamps, gaps = hours(start, end)
        rows = [
            {"instrument_id": spec.instrument_id, "period_end": t, "available_at": t, "side": "bid", "level": 0}
            for t in stamps
        ]
        return made("book_snapshots", rows, gaps)

    def option_history(self, asset_id, start, end):
        stamps, gaps = hours(start, end)
        one = f"synthetic:option:{asset_id}-240301-100-C"
        rows = [{"instrument_id": one, "period_end": t, "available_at": t, "mark": 0.1} for t in stamps]
        return made("option_quotes", rows, gaps)


def test_every_protocol_is_asked_and_no_name_occurs_twice():
    source = Everything(WORLD, Fixed(CLOCK))
    found = names(source)
    assert len(found) == len(set(found))
    assert all(re.fullmatch(r"[a-z_]+\.[a-z_]+", name) for name in found)
    tables = {name.split(".")[0] for name in found}
    assert tables >= {"asset_daily", "book_snapshots", "option_quotes"}
    assert {"asset_daily.split_equals_whole", "book_snapshots.gap_is_reported"} <= set(found)
    assert "asset_daily.gap_is_reported" not in found
    assert failures(source) == {}


# How the suite asks.


class Counting(SyntheticProvider):
    def __init__(self):
        super().__init__(WORLD, Fixed(CLOCK))
        self.asked = []

    def bars(self, spec, price_type, interval, start, end):
        self.asked.append((price_type, start, end))
        return super().bars(spec, price_type, interval, start, end)


def test_the_whole_window_is_asked_once_and_only_when_a_check_runs():
    source = Counting()
    checks = data_checks(source, PROBE, now=NOW)
    assert source.asked == []
    run_checks(checks)
    assert source.asked.count(("trade", PROBE.start, PROBE.end)) == 1
    assert {price for price, _, _ in source.asked} == {"trade"}


def test_an_exception_is_not_kept_as_an_answer():
    class FailsOnce(SyntheticProvider):
        failed = False

        def bars(self, spec, price_type, interval, start, end):
            if not self.failed:
                self.failed = True
                raise OSError("no connection")
            return super().bars(spec, price_type, interval, start, end)

    results = run_checks(data_checks(FailsOnce(WORLD, Fixed(CLOCK)), PROBE, now=NOW))
    bars = [r for r in results if r.name.startswith("bars.")]
    assert not bars[0].passed
    assert "OSError: no connection" in bars[0].detail
    assert all(r.passed for r in bars[1:])


def test_a_row_stands_on_one_of_the_cuts():
    source = Counting()
    run_checks(data_checks(source, replace(PROBE, end=PROBE.start + DAY + HOUR / 2), now=NOW))
    cuts = {end for _, start, end in source.asked if start == PROBE.start} - {PROBE.start + DAY + HOUR / 2}
    assert any(cut.minute == 0 for cut in cuts)
    assert any(cut.minute != 0 for cut in cuts)


class Garbage:
    name = "garbage"
    licences: Mapping[str, Any] = SyntheticProvider.licences

    def __init__(self, answer):
        self.answer = answer

    def funding(self, spec, start, end):
        return self.answer

    def instruments(self):
        return self.answer


@pytest.mark.parametrize(
    "answer",
    [
        None,
        Batch(pd.DataFrame()),
        Batch(pd.DataFrame({"x": [1]})),
        Batch(None),  # pyrefly: ignore[bad-argument-type]
        Batch(empty_frame("funding"), ("a gap",)),  # pyrefly: ignore[bad-argument-type]
        Batch(empty_frame("funding"), None),  # pyrefly: ignore[bad-argument-type]
    ],
)
def test_a_source_that_returns_anything_gets_a_failure(answer):
    checks = data_checks(Garbage(answer), PROBE, now=NOW)
    for check in checks:
        if check.name == "source.licence_record":
            continue
        with pytest.raises(ContractFailure) as found:
            check.run()
        assert "expected" in str(found.value)


@pytest.mark.parametrize("licences", [{}, {"world": "MIT"}, None])
def test_licences_that_are_none_fail(licences):
    source = Garbage(None)
    source.licences = licences
    assert "source.licence_record" in failures(source)


@pytest.mark.parametrize(("ahead", "passes"), [(0, True), (1, False)])
def test_a_licence_is_dated_at_most_today_in_the_far_east(ahead, passes):
    now = datetime(2026, 12, 24, 11, tzinfo=UTC)  # 2026-12-25 01:00 in UTC+14

    class Dated(FundingOnly):
        licences: Mapping[str, Licence] = MappingProxyType(
            {"world": replace(SyntheticProvider.licences["world"], read_on=date(2026, 12, 25) + ahead * DAY)}
        )

    east = now.astimezone(timezone(timedelta(hours=-10)))  # the zone of `now` changes nothing
    results = {r.name: r.passed for r in run_checks(data_checks(Dated(), PROBE, now=east))}
    assert results["source.licence_record"] is passes


def test_a_licence_needs_an_address():
    class NoAddress(FundingOnly):
        licences: Mapping[str, Licence] = MappingProxyType(
            {"world": replace(SyntheticProvider.licences["world"], terms_url="ask me")}
        )

    assert "ask me" in failures(NoAddress())["source.licence_record"]


def test_a_source_has_the_name_of_its_entry():
    def named(entry):
        return {r.name: r.detail for r in run_checks(data_checks(SYNTHETIC, PROBE, now=NOW, entry=entry))}

    assert named("synthetic")["source.name"] == ""
    assert "the name 'synthetic'" in named("other")["source.name"]
    assert "expected 'other'" in named("other")["source.name"]
    assert len(named("other")) == len(names(SYNTHETIC)) + 1


@pytest.mark.parametrize("basis", ["venue", "first_seen"])
def test_the_window_before_the_listing(basis):
    class Basis(Counting):
        def instruments(self):
            batch = super().instruments()
            return replace(batch, frame=batch.frame.assign(valid_from_basis=basis))

    source = Basis()
    run_checks(data_checks(source, PROBE, now=NOW))
    before = datetime(1900, 1, 1, tzinfo=UTC)
    window = (D0 - DAY, D0) if basis == "venue" else (before, before + DAY)
    assert ("trade", *window) in source.asked


def test_a_naive_answer_of_another_error_is_a_failure():
    class Crashes(SyntheticProvider):
        def bars(self, spec, price_type, interval, start, end):
            if start.tzinfo is None or end.tzinfo is None:
                raise TypeError("can't compare")
            return super().bars(spec, price_type, interval, start, end)

    detail = failures(Crashes(WORLD, Fixed(CLOCK)))["bars.naive_time_refused"]
    assert "TypeError" in detail


def test_an_interval_that_cannot_be_read_fails_the_gap_check():
    assert "1y" in failures(FundingOnlyBars(), replace(PROBE, interval="1y"))["bars.gap_is_reported"]


class FundingOnlyBars:
    name = "synthetic"
    licences = SyntheticProvider.licences

    def bars(self, spec, price_type, interval, start, end):
        return SYNTHETIC.bars(spec, price_type, "1h", start, end)


def test_run_checks_never_raises():
    def crash():
        raise RuntimeError("boom")

    def fine():
        pass

    assert run_checks([Check("a.b", crash), Check("a.c", fine)]) == (
        CheckResult("a.b", False, "RuntimeError: boom"),
        CheckResult("a.c", True, ""),
    )


def test_a_contract_failure_is_an_assertion():
    assert issubclass(ContractFailure, AssertionError)


def test_the_package_does_not_need_pytest():
    code = "import sys; sys.modules['pytest'] = None; import crypto_quant.testing"
    cmd = [sys.executable, "-c", code]  # fixed script, current interpreter
    assert subprocess.run(cmd, check=False).returncode == 0  # ruff: ignore[subprocess-without-shell-equals-true]


# A gap has to cover the whole of what is missing.


def holed(first_hour, hours_dropped, gap_start, gap_end):
    """Bars without some hours of day 9, with one gap of the given hours of that day."""
    day = D0 + 9 * DAY

    class Holed(SyntheticProvider):
        def bars(self, spec, price_type, interval, start, end):
            batch = super().bars(spec, price_type, interval, start, end)
            frame = batch.frame
            if frame.empty:
                return batch
            low, high = day + first_hour * HOUR, day + (first_hour + hours_dropped) * HOUR
            frame = frame[(frame["period_start"] < low) | (frame["period_start"] >= high)]
            gap = Gap(day + gap_start * HOUR, day + gap_end * HOUR, "empty")
            return replace(batch, frame=frame, gaps=(*batch.gaps, gap))

    return Holed(WORLD, Fixed(CLOCK))


@pytest.mark.parametrize(("dropped", "gap"), [(1, (5, 5)), (3, (5, 7)), (3, (6, 8))], ids=["instant", "short", "late"])
def test_a_gap_that_does_not_cover_the_hole_is_not_enough(dropped, gap):
    assert "bars.gap_is_reported" in failures(holed(5, dropped, *gap))


def test_a_gap_that_covers_the_missing_bars_is_enough():
    assert "bars.gap_is_reported" not in failures(holed(5, 3, 5, 8))


def without_funding(stamp, gap=None):
    class Without(SyntheticProvider):
        def funding(self, spec, start, end):
            batch = super().funding(spec, start, end)
            batch = rows_changed(batch, lambda frame: frame[frame["period_end"] != stamp])
            if gap is None or not start <= stamp < end:
                return batch
            return replace(batch, gaps=(*batch.gaps, Gap(gap[0], gap[1], "empty")))

    return Without(WORLD, Fixed(CLOCK))


def test_a_gap_without_length_hides_no_lost_funding_row():
    stamp = D0 + 9 * DAY + 8 * HOUR
    detail = failures(without_funding(stamp, (stamp, stamp)))["funding.gap_is_reported"]
    assert "ts_raw" in detail  # the nominal stamp belongs in period_end, the late one in ts_raw


def test_a_funding_row_lost_right_after_the_interval_gets_shorter_is_found():
    probe = probe_of("perp:BBBUSDX", D0 + 29 * DAY, D0 + 32 * DAY)
    assert "funding.gap_is_reported" in failures(without_funding(D0 + 30 * DAY + 4 * HOUR), probe)


# Gaps in other words.


class GapWhenEmpty(SyntheticProvider):
    """Trades with a gap whenever an answer has no row, and without one else."""

    def trades(self, scope, start, end):
        batch = super().trades(scope, start, end)
        return replace(batch, gaps=(Gap(start, end, "empty"),) if batch.frame.empty else ())


def one_gap_each(frame, start, end, stamps, column, width):
    """One gap for each stamp of the grid that has no row, as a venue may word it."""
    present = set(frame[column])
    stamp, gaps = D0, []
    while stamp < min(end, CLOCK):
        if stamp >= start and stamp not in present:
            gaps.append(Gap(stamp, stamp + width, "empty"))
        stamp += width
    return tuple(gaps)


class GapForEachBar(SyntheticProvider):
    def bars(self, spec, price_type, interval, start, end):
        batch = super().bars(spec, price_type, interval, start, end)
        if start < D0:
            return batch
        return replace(batch, gaps=one_gap_each(batch.frame, start, end, None, "period_start", HOUR))


def one_funding_gap(before):
    """Funding without the stamp of day 10 at 08:00, worded [t - 8 h, t) or [t, t + 8 h)."""
    stamp = D0 + 10 * DAY + 8 * HOUR
    window = (stamp - 8 * HOUR, stamp) if before else (stamp, stamp + 8 * HOUR)

    class One(SyntheticProvider):
        def funding(self, spec, start, end):
            batch = super().funding(spec, start, end)
            batch = rows_changed(batch, lambda frame: frame[frame["period_end"] != stamp])
            if not start <= stamp < end:
                return batch
            clipped = max(window[0], start), min(window[1], end)
            return replace(batch, gaps=(*batch.gaps, Gap(*clipped, "empty")))

    return One(WORLD, Fixed(CLOCK))


CUT_IN_THE_OUTAGE = probe_of(start=D0 + 10 * DAY, end=D0 + 10 * DAY + 13 * HOUR)  # the middle is 06:30
ODD |= {
    "a clock that moves, around it": (
        SyntheticProvider(WORLD, Ticking(CLOCK)),
        probe_of(start=CLOCK - 2 * DAY, end=CLOCK + 2 * DAY),
    ),
    "trades with a gap when empty": (GapWhenEmpty(WORLD, Fixed(CLOCK)), probe_of(start=D0 - 2 * DAY, end=D0 + DAY)),
    "a gap for each missing bar": (GapForEachBar(WORLD, Fixed(CLOCK)), CUT_IN_THE_OUTAGE),
    "a funding gap before its stamp": (
        one_funding_gap(True),
        probe_of(start=D0 + 9 * DAY, end=D0 + 11 * DAY + 8 * HOUR),
    ),  # cut at 04:00
    "a funding gap after its stamp": (
        one_funding_gap(False),
        probe_of(start=D0 + 9 * DAY, end=D0 + 12 * DAY),
    ),  # cut at 12:00
}


def test_the_parts_may_name_more_but_not_less():
    class Renamed(SyntheticProvider):
        def bars(self, spec, price_type, interval, start, end):
            batch = super().bars(spec, price_type, interval, start, end)
            if start == PROBE.start and end == PROBE.end:
                return batch
            return replace(batch, gaps=tuple(replace(gap, reason="error") for gap in batch.gaps))

    detail = failures(Renamed(WORLD, Fixed(CLOCK)))["bars.split_equals_whole"]
    assert "(empty)" in detail


# A suite that saw no data has not passed.


class NoData(SyntheticProvider):
    def bars(self, spec, price_type, interval, start, end):
        return Batch(empty_frame("bars"), (Gap(start, end, "error", "the quota is used up"),))

    def status(self):
        return Batch(empty_frame("venue_status"), (Gap(CLOCK, CLOCK, "error", "no key"),))


def test_a_source_without_data_does_not_pass():
    failed = failures(NoData(WORLD, Fixed(CLOCK)))
    assert "error: the quota is used up" in failed["bars.has_rows"]
    assert "error: no key" in failed["venue_status.has_rows"]


# The rows answer the question.


def answers_instead(**asked):
    """Bars of another question than the one that was asked."""
    other = SPECS.at("synthetic:perp:BBBUSDX", D0 + 8 * DAY).spec

    class Instead(SyntheticProvider):
        def bars(self, spec, price_type, interval, start, end):
            one = other if "spec" in asked else spec
            return super().bars(one, asked.get("price_type", price_type), interval, start, end)

    return Instead(WORLD, Fixed(CLOCK))


def other_interval(frame, start, end):
    frame["interval"] = "4h"
    return frame


def a_millisecond_early(frame, start, end):
    frame["period_end"] -= timedelta(milliseconds=1)
    return frame


@pytest.mark.parametrize(
    "source",
    [
        answers_instead(spec=True),
        answers_instead(price_type="mark"),
        bars_fault(other_interval)(SYNTHETIC),
        bars_fault(a_millisecond_early)(SYNTHETIC),
    ],
    ids=["another instrument", "another price type", "another interval", "an early end"],
)
def test_rows_of_another_question_are_refused(source):
    assert "bars.as_asked" in failures(source)


def test_another_series_is_refused():
    class Other(SyntheticProvider):
        def series(self, series_id, start, end):
            batch = super().series(series_id, start, end)
            return rows_changed(batch, lambda frame: frame.assign(series_id="BBB-INDEX"))

    assert "series.as_asked" in failures(Other(WORLD, Fixed(CLOCK)))


def test_no_window_is_asked_twice_when_the_cuts_are_the_same():
    source = Counting()
    run_checks(
        check
        for check in data_checks(source, probe_of(start=D0 + 8 * DAY, end=D0 + 9 * DAY), now=NOW)
        if check.name == "bars.split_equals_whole"
    )
    assert len(source.asked) == len(set(source.asked)) == 3


def test_open_interest_is_not_asked_for_a_spot():
    assert not [name for name in names(SYNTHETIC, probe_of("spot:AAAUSDX")) if name.startswith("open_interest")]


# The row of the switch itself: its gap may be worded with either interval, before or after the stamp.

DOWN = D0 + 30 * DAY  # BBB: the last row of the 8 h interval; 4 h after it
UP = D0 + 31 * DAY  # made here: 8 h after it


class BackToEightHours(SyntheticProvider):
    """BBB, with funding every 8 h again after ``UP``."""

    def funding(self, spec, start, end):
        def slower(frame):
            later = frame["period_end"] > UP
            frame = frame[~later | (frame["period_end"].dt.hour % 8 == 0)].copy()
            frame.loc[frame["period_end"] > UP, "interval_h"] = 8
            return frame

        return rows_changed(super().funding(spec, start, end), slower)


def without_switch(stamp, before, after, source=SyntheticProvider):
    """Funding without the row of ``stamp``, with a gap from ``before`` hours before it to ``after`` hours after."""

    class Without(source):
        def funding(self, spec, start, end):
            batch = super().funding(spec, start, end)
            batch = rows_changed(batch, lambda frame: frame[frame["period_end"] != stamp])
            if not start <= stamp < end:
                return batch
            gap = Gap(max(stamp - before * HOUR, start), min(stamp + after * HOUR, end), "empty")
            return replace(batch, gaps=(*batch.gaps, gap))

    return Without(WORLD, Fixed(CLOCK))


SWITCH_PROBE = probe_of("perp:BBBUSDX", D0 + 29 * DAY, D0 + 32 * DAY)
WORDINGS = {"[t-8h, t)": (8, 0), "[t-4h, t)": (4, 0), "[t, t+4h)": (0, 4), "[t, t+8h)": (0, 8)}
SWITCHES = {"8 h to 4 h": (DOWN, SyntheticProvider), "4 h to 8 h": (UP, BackToEightHours)}
ODD |= {
    f"the row of the switch from {switch} missing, {wording}": (without_switch(stamp, *hours, source), SWITCH_PROBE)
    for switch, (stamp, source) in SWITCHES.items()
    for wording, hours in WORDINGS.items()
}
ODD["funding from 4 h to 8 h"] = (BackToEightHours(WORLD, Fixed(CLOCK)), SWITCH_PROBE)


@pytest.mark.parametrize(("stamp", "source"), SWITCHES.values(), ids=SWITCHES)
def test_a_lost_row_of_a_switch_is_found_and_named_by_its_stamp(stamp, source):
    detail = failures(without_switch(stamp, 0, 0, source), SWITCH_PROBE)["funding.gap_is_reported"]
    assert f"no row from {stamp.isoformat()} to {stamp.isoformat()} " in detail
