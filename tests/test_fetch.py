"""Long downloads on an invented source: what is asked, in which order it is written, and what is called done."""

from __future__ import annotations

from dataclasses import replace
from datetime import timedelta
from typing import Any

import pandas as pd
import pytest

from crypto_quant import coverage as coverage_module
from crypto_quant.coverage import Coverage
from crypto_quant.errors import SchemaError, StorageError
from crypto_quant.fetch import OPTION_TRADES, Estimate, _is_begun, estimate, fetch_trades, store_window
from crypto_quant.models import Batch, Gap, empty_frame
from crypto_quant.storage import Store
from tests.tape import D0, DAY, HOUR, NOW, Tape, download, failure, trade

WEEK = 7 * DAY
SETTLE = 8 * HOUR
GB = 10**9
US, MS = timedelta(microseconds=1), timedelta(milliseconds=1)


@pytest.fixture
def store(tmp_path):
    return Store(tmp_path / "store")


@pytest.fixture
def tape():
    return Tape()


class Run:
    """One call of ``fetch_trades`` with the shipped values, and what it said on the way."""

    def __init__(self, **changes):
        self.estimates: list[Estimate] = []
        self.steps: list[tuple[int, int]] = []
        self.asked_for_space = 0
        self.changes = changes

    def __call__(self, source, store, days=3, **changes):
        def confirm(found):
            self.estimates.append(found)
            return found.allowed

        def free_bytes():
            self.asked_for_space += 1
            return 1000 * GB

        arguments: dict[str, Any] = {
            "scopes": ("BTC",),
            "start": D0,
            "end": D0 + days * DAY,
            "now": NOW,
            "settle": SETTLE,
            "estimate_days": 7,
            "max_failed_days": 3,
            "min_free_gb": 5,
            "confirm": confirm,
            "free_bytes": free_bytes,
            "progress": lambda done, total: self.steps.append((done, total)),
        }
        return fetch_trades(source, store, **(arguments | self.changes | changes))


@pytest.fixture
def run():
    return Run()


def days(*numbers):
    return [(D0 + n * DAY, D0 + (n + 1) * DAY) for n in numbers]


def missing(store, start=D0, end=D0 + 3 * DAY, scope="BTC"):
    return list(Coverage(store).missing(OPTION_TRADES, "deribit", scope, (start, end)))


def recorded(store):
    """The gaps of the store as (scope, start, end, reason)."""
    frame = Coverage(store).gaps(OPTION_TRADES)
    return list(zip(frame["scope"], frame["start"], frame["end"], frame["reason"], strict=True))


def stamps(store):
    return [stamp.to_pydatetime() for stamp in store.read("trades")["period_end"].sort_values()]


# --- the estimate ---


def test_estimate():
    assert estimate([(7, 7, 9 * WEEK)], 7, free=100, min_free=30) == Estimate(70, 37, True)  # the first week is stored
    assert not estimate([(7, 7, 10 * WEEK)], 7, free=100, min_free=31).allowed


def test_the_edge_of_the_estimate_and_its_rounding():
    assert estimate([(7, 7, 9 * WEEK)], 7, free=100, min_free=37).allowed
    assert not estimate([(7, 7, 9 * WEEK)], 7, free=100, min_free=38).allowed
    assert estimate([(10, 3, DAY)], 10, free=100, min_free=0).bytes_expected == 14  # 13.3, rounded up
    assert estimate([(10, 3, DAY)] * 3, 30, free=100, min_free=0).bytes_expected == 40  # once, not for each scope


def test_the_estimate_of_a_very_large_download_is_exact():
    assert estimate([(10**15, 1, 4999 * DAY)], 10**15, free=0, min_free=0).bytes_expected == 5 * 10**18


def test_it_stops_after_a_week_when_it_would_not_fit(store, tape, run):
    report = run(tape, store, days=20, free_bytes=lambda: 5 * GB)
    assert tape.windows() == days(*range(7))  # nothing more was asked of the source
    assert missing(store, end=D0 + 20 * DAY) == [(D0 + 7 * DAY, D0 + 20 * DAY)]
    assert (report.stopped, report.days_done, report.days_left, report.gaps) == ("estimate", 7, 13, ())
    (found,) = run.estimates
    taken = store.size("trades") + store.size("downloads")
    assert report.bytes == taken
    assert found.bytes_expected == -(-taken * 20 // 7)
    assert found.bytes_free_after == 5 * GB - (found.bytes_expected - taken)


def test_an_estimate_that_fits_is_asked_once_and_the_run_goes_on(store, tape, run):
    report = run(tape, store, days=20)
    assert tape.windows() == days(*range(20))
    assert (len(run.estimates), report.stopped, report.rows, report.days_left) == (1, "", 40, 0)
    assert missing(store, end=D0 + 20 * DAY) == []


@pytest.mark.parametrize("count", [3, 7])
def test_without_days_left_after_the_first_ones_there_is_no_question(store, tape, run, count):
    assert run(tape, store, days=count, confirm=pytest.fail).stopped == ""


def test_the_days_of_the_estimate_are_those_of_the_file(store, tape, run):
    run(tape, store, days=20, free_bytes=lambda: 5 * GB, estimate_days=2)
    assert tape.windows() == days(0, 1)


def test_empty_days_before_the_data_do_not_count_for_the_estimate(store, run, tmp_path):
    tape = Tape({"BTC": D0 + 10 * DAY})
    report = run(tape, store, days=30, free_bytes=lambda: 5 * GB)
    assert tape.windows() == days(*range(17))
    other, plain = Store(tmp_path / "other"), Run()
    plain(Tape({"BTC": D0 + 10 * DAY}), other, start=D0 + 10 * DAY, end=D0 + 30 * DAY, free_bytes=lambda: 5 * GB)
    ((found,), (other_found,)) = run.estimates, plain.estimates
    assert found.bytes_free_after == other_found.bytes_free_after  # measured on the days with data alone
    assert recorded(store) == [("BTC", D0, D0 + 10 * DAY, "empty")]
    assert report.first_rows == {"BTC": D0 + 10 * DAY + 5 * HOUR}


def test_an_empty_day_between_the_first_ones_is_not_one_of_them(store, tape, run):
    tape.answer = lambda scope, start, end: failure(start, end, "empty") if start == D0 + DAY else None
    run(tape, store, days=20, free_bytes=lambda: 5 * GB)
    assert tape.windows() == days(*range(8))
    (found,) = run.estimates
    taken = store.size("trades") + store.size("downloads")  # what came on the empty day too
    assert found.bytes_expected == -(-taken * (8 + 12) // 8)  # and its time


class Hourly(Tape):
    """Ten trades in each hour, so that a part of a day has its share of the day."""

    def usual(self, scope, start, end):
        stamps = pd.date_range(start, end, freq="6min", inclusive="left")
        rows = pd.concat([trade(scope, start)] * len(stamps), ignore_index=True)
        rows = rows.assign(venue_trade_id=[f"{scope}-{one:%Y%m%d%H%M}" for one in stamps], price=range(len(rows)))
        rows = rows.assign(ts_raw=stamps, period_end=stamps, available_at=stamps).astype({"price": float})
        return Batch(rows, (), (download(len(rows), start, scope),))


def test_the_estimate_of_a_resume_that_begins_with_parts_of_days(store, run):
    last = D0 + 101 * DAY
    for n in range(7):  # only the last hour of each is missing
        Coverage(store).mark(
            OPTION_TRADES, "deribit", "BTC", (D0 + n * DAY, D0 + (n + 1) * DAY - HOUR), rows=1, bytes=1, now=NOW
        )
    report = run(Hourly(), store, end=last)
    (found,) = run.estimates
    assert (report.stopped, missing(store, end=last)) == ("", [])
    assert 0.97 * report.bytes < found.bytes_expected < 1.03 * report.bytes


@pytest.mark.parametrize("heals", [True, False])
@pytest.mark.parametrize("day", [0, 3])
def test_a_gap_of_a_millisecond_in_the_sample_says_nothing_about_the_size(store, run, heals, day):
    hole = D0 + day * DAY + 9 * HOUR  # all else of the first week of BTC is done; of ETH nothing is
    for done in (D0, hole), (hole + MS, D0 + WEEK):
        Coverage(store).mark(OPTION_TRADES, "deribit", "BTC", done, rows=1, bytes=1, now=NOW)
    tape = Hourly()
    tape.answer = lambda scope, start, end: failure(start, end) if end - start == MS and not heals else None
    report = run(tape, store, days=40, scopes=("BTC", "ETH"), free_bytes=lambda: GB, min_free_gb=0.9)
    (found,) = run.estimates
    assert (report.stopped, report.days_left) == ("", 0)
    assert 0.97 * report.bytes < found.bytes_expected < 1.03 * report.bytes


def test_a_day_with_rows_in_a_part_only_does_not_belong_to_the_sample(store, tape, run):
    Coverage(store).mark(OPTION_TRADES, "deribit", "BTC", (D0, D0 + 12 * HOUR), rows=1, bytes=1, now=NOW)
    run(tape, store, days=20, estimate_days=2, free_bytes=lambda: 5 * GB)
    assert tape.windows() == [(D0 + 12 * HOUR, D0 + DAY), *days(1, 2)]


def test_a_part_of_a_day_after_the_sample_needs_its_share(store, tape, run):
    Coverage(store).mark(OPTION_TRADES, "deribit", "BTC", (D0 + DAY, D0 + DAY + 18 * HOUR), rows=1, bytes=1, now=NOW)
    run(tape, store, days=3, estimate_days=1, free_bytes=lambda: 5 * GB)
    taken = store.size("trades") + store.size("downloads")
    assert run.estimates[0].bytes_expected == -(-taken * 9 // 4)  # a day, a quarter of one, and a day


def test_without_a_whole_day_there_is_no_question(store, tape, run):
    for n in range(9):
        done = (D0 + n * DAY, D0 + n * DAY + HOUR)
        Coverage(store).mark(OPTION_TRADES, "deribit", "BTC", done, rows=1, bytes=1, now=NOW)
    assert run(tape, store, days=9, estimate_days=1, confirm=pytest.fail).rows == 18


def test_a_part_of_a_day_that_is_missing_needs_its_share():
    assert estimate([(240, 2, DAY + 6 * HOUR)], 300, free=1000, min_free=0) == Estimate(450, 850, True)


def test_the_estimate_of_a_resume_that_begins_with_one_scope(store, run):
    scopes, last = ("BTC", "BTC_USDC", "ETH", "ETH_USDC"), D0 + 40 * DAY
    for scope in scopes[1:]:
        Coverage(store).mark(OPTION_TRADES, "deribit", scope, (D0, D0 + WEEK), rows=1, bytes=1, now=NOW)
    report = run(Hourly(), store, end=last, scopes=scopes)
    (found,) = run.estimates
    assert (report.stopped, report.days_done) == ("", 40 + 3 * 33)
    assert 0.9 * report.bytes < found.bytes_expected < 1.1 * report.bytes


def test_a_scope_that_was_not_asked_takes_the_largest_rate_of_the_others():
    parts = [(100, 1, DAY), (100, 2, DAY), (0, 0, 3 * DAY)]
    assert estimate(parts, 200, free=1000, min_free=0) == Estimate(200 + 100 + 50 + 300, 550, True)
    assert estimate([(0, 1, DAY), (7, 1, DAY)], 7, free=100, min_free=0).bytes_expected == 14  # asked, and nothing came
    with pytest.raises(ValueError, match="no whole day"):
        estimate([(0, 0, DAY)], 0, free=100, min_free=0)


def test_two_coins_have_one_estimate(store, tape, run):
    report = run(tape, store, days=20, scopes=("BTC", "ETH"), free_bytes=lambda: 5 * GB)
    both = [(scope, *window) for window in days(*range(7)) for scope in ("BTC", "ETH")]
    assert tape.asked == both  # the first week of both, day by day, then one question over the sum
    (found,) = run.estimates
    assert found.bytes_expected == -(-(store.size("trades") + store.size("downloads")) * 20 // 7)
    assert (report.days_done, report.days_left) == (14, 26)


def test_a_scope_with_data_is_enough_for_a_day_of_the_estimate(store, run):
    tape = Tape({"ETH": D0 + 300 * DAY})
    run(tape, store, days=20, scopes=("ETH", "BTC"), free_bytes=lambda: 5 * GB)
    assert len(tape.asked) == 14


# --- what is asked ---


def test_each_day_is_stored_before_the_next_is_asked(store, tape, run):
    def answer(scope, start, end):
        if start == D0 + 2 * DAY:
            raise RuntimeError("the code of the source")

    tape.answer = answer
    with pytest.raises(RuntimeError, match="the code of the source"):
        run(tape, store)
    assert stamps(store) == [D0 + n * DAY + hour * HOUR for n in (0, 1) for hour in (5, 17)]
    assert missing(store) == days(2)
    assert recorded(store) == []


def test_resume_asks_only_for_what_is_missing(store, tape, run):
    record = Coverage(store)
    for n in (0, 1, 3):
        record.mark(OPTION_TRADES, "deribit", "BTC", days(n)[0], rows=1, bytes=1, now=NOW)
    run(tape, store, days=7)
    assert tape.windows() == days(2, 4, 5, 6)


def test_a_part_of_a_day_that_is_missing_is_asked_alone(store, tape, run):
    noon = D0 + 12 * HOUR
    Coverage(store).mark(OPTION_TRADES, "deribit", "BTC", (noon, noon + HOUR), rows=1, bytes=1, now=NOW)
    report = run(tape, store, days=1)
    assert tape.windows() == [(D0, noon), (noon + HOUR, D0 + DAY)]
    assert (report.days_done, run.steps, missing(store, end=D0 + DAY)) == (1, [(1, 1)], [])


def test_a_period_that_starts_in_the_middle_of_a_day(store, tape, run):
    start = D0 + 13 * HOUR + US
    report = run(tape, store, start=start, end=D0 + 2 * DAY + HOUR)
    assert tape.windows() == [(start, D0 + DAY), *days(1), (D0 + 2 * DAY, D0 + 2 * DAY + HOUR)]
    assert report.days_done == 3
    assert missing(store, start=D0, end=D0 + 2 * DAY) == [(D0, start)]


def test_all_scopes_of_a_day_come_before_the_next_day(store, tape, run):
    run(tape, store, days=2, scopes=("BTC", "BTC_USDC", "BTC"))
    assert tape.asked == [(scope, *window) for window in days(0, 1) for scope in ("BTC", "BTC_USDC")]
    assert run.steps == [(1, 4), (2, 4), (3, 4), (4, 4)]


def test_nothing_is_asked_for_twice(store, tape, run):
    run(tape, store)
    tape.asked.clear()
    report = run(tape, store)
    assert (tape.asked, report.rows, report.days_done, report.days_left) == ([], 0, 0, 0)


def test_a_run_that_is_killed_and_goes_on_gives_the_same_store(store, tmp_path, run):
    whole, broken = Store(tmp_path / "whole"), Tape({"BTC": D0 + DAY})
    run(Tape({"BTC": D0 + DAY}), whole, days=6, scopes=("BTC", "ETH"))
    count = []

    def answer(scope, start, end):
        count.append(scope)
        if len(count) in {4, 9}:
            raise KeyboardInterrupt

    broken.answer = answer
    for _ in range(2):
        with pytest.raises(KeyboardInterrupt):
            run(broken, store, days=6, scopes=("BTC", "ETH"))
    run(broken, store, days=6, scopes=("BTC", "ETH"))
    pd.testing.assert_frame_equal(store.read("trades"), whole.read("trades"))
    assert recorded(store) == recorded(whole)
    for scope in ("BTC", "ETH"):
        assert missing(store, end=D0 + 6 * DAY, scope=scope) == missing(whole, end=D0 + 6 * DAY, scope=scope)


# --- what is called done ---


def test_an_empty_day_inside_the_period_is_a_gap_and_the_run_goes_on(store, tape, run):
    tape.answer = lambda scope, start, end: failure(start, end, "empty") if start == D0 + DAY else None
    report = run(tape, store)
    assert tape.windows() == days(0, 1, 2)
    assert recorded(store) == [("BTC", D0 + DAY, D0 + 2 * DAY, "empty")]
    assert missing(store) == days(1)
    assert report.gaps == (Gap(D0 + DAY, D0 + 2 * DAY, "empty", "status 500"),)


def test_neighbouring_days_without_data_are_one_gap(store, run):
    run(Tape({"BTC": D0 + 2 * DAY}), store)
    assert recorded(store) == [("BTC", D0, D0 + 2 * DAY, "empty")]


def test_a_gap_in_the_middle_of_a_day_is_not_done(store, tape, run):
    low, high = D0 + 6 * HOUR, D0 + 7 * HOUR
    tape.answer = lambda *window: replace(tape.usual(*window), gaps=(Gap(low, high, "error", "x"),))
    report = run(tape, store, days=1)
    assert missing(store, end=D0 + DAY) == [(low, high)]
    assert recorded(store) == [("BTC", low, high, "error")]
    assert (len(stamps(store)), report.rows, len(report.gaps)) == (2, 2, 1)
    done = store.read("coverage").query("state == 'done'").sort_values("start")
    assert list(zip(done["rows"], done["bytes"], strict=True)) == [(2, 1002), (0, 0)]


def test_downloads_are_stored_also_for_a_day_with_a_gap(store, tape, run):
    tape.answer = lambda scope, start, end: failure(start, end)
    run(tape, store, days=1)
    assert store.read("downloads")["url"].tolist() == [download(0, D0).url]


def test_the_last_eight_hours_are_never_marked_as_done(store, tape, run):
    now = D0 + 2 * DAY + 20 * HOUR + 300 * US
    report = run(tape, store, days=5, now=now)
    assert tape.windows()[-1] == (D0 + 2 * DAY, now)  # and nothing after the clock
    assert stamps(store)[-1] == D0 + 2 * DAY + 17 * HOUR  # stored
    assert missing(store, end=now) == [(now - SETTLE, now)]
    assert (recorded(store), report.gaps, report.days_left) == ([], (), 0)
    tape.asked.clear()
    run(tape, store, days=5, now=now)
    assert tape.windows() == [(now - SETTLE, now)]


def test_a_gap_is_cut_where_the_last_eight_hours_begin(store, tape, run):
    now = D0 + 20 * HOUR
    edge = now - SETTLE
    tape.answer = lambda scope, start, end: Batch(empty_frame("trades"), (Gap(edge - HOUR, end, "empty", "x"),))
    report = run(tape, store, days=1, now=now)
    assert recorded(store) == [("BTC", edge - HOUR, edge, "empty")]
    assert missing(store, end=now) == [(edge - HOUR, now)]
    assert report.gaps == (Gap(edge - HOUR, edge, "empty", "x"),)


@pytest.mark.parametrize(("early", "told"), [(HOUR - US, False), (HOUR, True)])
@pytest.mark.parametrize("now", [D0 + 20 * HOUR, D0 + DAY + 8 * HOUR])  # the 8 hours begin in the window, or at its end
def test_an_empty_end_that_begins_just_before_the_last_eight_hours_can_still_fill(store, tape, run, early, told, now):
    low = now - SETTLE - early
    tape.answer = lambda *window: replace(tape.usual(*window), gaps=(Gap(low, max(low, window[2]), "empty", "x"),))
    report = run(tape, store, days=1, now=now)
    assert bool(report.gaps) is told
    assert recorded(store) == [("BTC", low, now - SETTLE, "empty")]
    assert missing(store, end=min(now, D0 + DAY)) == [(low, min(now, D0 + DAY))]


def test_an_empty_stretch_that_ends_before_the_window_is_reported(store, tape, run):
    now = D0 + 20 * HOUR
    hole = Gap(now - SETTLE - HOUR / 2, now - SETTLE - HOUR / 4, "empty", "x")
    tape.answer = lambda *window: replace(tape.usual(*window), gaps=(hole,))
    assert run(tape, store, days=1, now=now).gaps == (hole,)


def test_a_failure_in_the_last_eight_hours_is_reported_and_not_recorded(store, tape, run):
    start, now = D0 + HOUR, D0 + 6 * HOUR
    tape.answer = lambda scope, low, high: failure(low, high)
    report = run(tape, store, start=start, now=now)
    assert report.gaps == (Gap(start, now, "error", "status 500"),)
    assert store.read("coverage").empty
    tape.answer = lambda scope, low, high: failure(low, high, "empty")
    assert run(tape, store, start=start, now=now).gaps == ()  # it can still fill


def test_the_gap_of_a_source_is_cut_to_its_window(store, tape, run):
    end = D0 + 10 * HOUR + 300 * US
    late = D0 + 10 * HOUR + timedelta(milliseconds=1)
    tape.answer = lambda *window: replace(tape.usual(*window), gaps=(Gap(D0 + 9 * HOUR, late, "error", "x"),))
    report = run(tape, store, end=end)
    assert recorded(store) == [("BTC", D0 + 9 * HOUR, end, "error")]
    assert report.gaps[0].end == end
    assert missing(store, end=D0 + DAY) == [(D0 + 9 * HOUR, D0 + DAY)]


@pytest.mark.parametrize("stamp", [D0 + HOUR, NOW])
def test_a_gap_that_does_not_say_where_counts_for_the_whole_window(store, tape, run, stamp):
    tape.answer = lambda *window: replace(tape.usual(*window), gaps=(Gap(stamp, stamp, "error", "x"),))
    run(tape, store, days=1)
    assert recorded(store) == [("BTC", D0, D0 + DAY, "error")]
    assert missing(store, end=D0 + DAY) == days(0)


def test_a_window_without_a_row_and_without_a_gap_is_done(store, tape, run):
    tape.answer = lambda *window: Batch(empty_frame("trades"))  # the venue answered with trades of other coins
    run(tape, store, days=1)
    assert missing(store, end=D0 + DAY) == []


def test_two_scopes_of_which_one_fails(store, tape, run):
    tape.answer = lambda scope, start, end: failure(start, end) if (scope, start) == ("BTC", D0 + DAY) else None
    run(tape, store, scopes=("BTC", "BTC_USDC"))
    assert missing(store) == days(1)
    assert missing(store, scope="BTC_USDC") == []
    assert recorded(store) == [("BTC", D0 + DAY, D0 + 2 * DAY, "error")]


def refuse(*args, **kwargs):
    raise StorageError("the disk is full")


@pytest.mark.parametrize(
    ("owner", "method", "rows", "gaps"),
    [(Store, "append_batch", 0, 0), (Coverage, "mark_gaps", 1, 0), (Coverage, "mark", 1, 1)],
)
def test_a_disk_that_refuses_at_any_step_leaves_nothing_called_done(
    store, tape, run, monkeypatch, owner, method, rows, gaps
):
    low, high = D0 + 6 * HOUR, D0 + 7 * HOUR
    tape.answer = lambda *window: replace(tape.usual(*window), gaps=(Gap(low, high, "error", "x"),))
    monkeypatch.setattr(owner, method, refuse)
    with pytest.raises(StorageError):
        run(tape, store, days=1)
    assert missing(store, end=D0 + DAY) == days(0)
    assert (len(stamps(store)) > 0, len(recorded(store))) == (bool(rows), gaps)


def test_a_refusal_between_two_marks_leaves_the_rest_missing(store, tape, run, monkeypatch):
    low, high = D0 + 6 * HOUR, D0 + 7 * HOUR
    tape.answer = lambda *window: replace(tape.usual(*window), gaps=(Gap(low, high, "error", "x"),))
    real, count = coverage_module.Coverage.mark, []

    def second(self, *args, **kwargs):
        count.append(args)
        return real(self, *args, **kwargs) if len(count) == 1 else refuse()

    monkeypatch.setattr(coverage_module.Coverage, "mark", second)
    with pytest.raises(StorageError):
        run(tape, store, days=1)
    assert missing(store, end=D0 + DAY) == [(low, D0 + DAY)]


# --- what stops a run ---


def test_free_space_is_checked_before_every_day(store, tape, run):
    left = [1000 * GB] * 8 + [5 * GB - 1]
    report = run(tape, store, days=12, scopes=("BTC", "ETH"), free_bytes=lambda: left.pop(0))
    assert tape.windows() == tape.windows("ETH") == days(*range(8))
    assert report.stopped == "disk"
    assert (report.days_done, report.days_left, len(report.gaps)) == (16, 8, 2)
    assert recorded(store) == [(scope, D0 + 8 * DAY, D0 + 12 * DAY, "disk") for scope in ("BTC", "ETH")]
    assert left == []


def test_exactly_the_least_free_space_is_enough(store, tape, run):
    assert run(tape, store, free_bytes=lambda: 5 * GB).stopped == ""
    assert run(tape, store, start=D0 + 4 * DAY, end=D0 + 5 * DAY, min_free_gb=0, free_bytes=lambda: 0).stopped == ""


def test_without_free_space_nothing_is_asked_for_at_all(store, tape, run):
    now = D0 + 2 * DAY + 20 * HOUR
    done = (D0 + 12 * HOUR, D0 + 13 * HOUR)
    Coverage(store).mark(OPTION_TRADES, "deribit", "BTC", done, rows=1, bytes=1, now=NOW)
    report = run(tape, store, now=now, free_bytes=lambda: 0)
    assert (tape.asked, report.stopped, report.days_done, report.days_left) == ([], "disk", 0, 3)
    assert recorded(store) == [("BTC", D0, done[0], "disk"), ("BTC", done[1], now - SETTLE, "disk")]
    assert report.gaps == tuple(Gap(low, high, "disk", "less than 5 GB free") for _, low, high, _ in recorded(store))


def test_a_disk_that_is_full_before_the_estimate_is_called_full(store, tape, run):
    left = [1000 * GB] * 7 + [0]
    assert run(tape, store, days=20, free_bytes=lambda: left.pop(0), confirm=pytest.fail).stopped == "disk"


def test_a_venue_that_stopped_answering_ends_the_run(store, tape, run):
    tape.answer = lambda scope, start, end: failure(start, end) if start >= D0 + DAY else None
    report = run(tape, store, days=20, scopes=("BTC", "ETH"))
    assert tape.windows() == days(0, 1, 2, 3)
    assert (report.stopped, report.days_done, report.days_left) == ("failures", 7, 33)
    assert tape.windows("ETH") == days(0, 1, 2)  # the run ends at once
    assert [row for row in recorded(store) if row[0] == "BTC"] == [("BTC", D0 + DAY, D0 + 4 * DAY, "error")]
    assert missing(store, start=D0 + 4 * DAY, end=D0 + 20 * DAY) == [(D0 + 4 * DAY, D0 + 20 * DAY)]  # and no row


def fails_on(*numbers, scope="BTC"):
    """An answer that fails on these days for one scope."""
    return lambda asked, start, end: failure(start, end) if asked == scope and (start - D0) // DAY in numbers else None


def test_old_gaps_that_cannot_be_healed_do_not_keep_a_run_from_the_new_days(store, tape, run):
    broken = [D0 + n * DAY + 9 * HOUR for n in (2, 7, 12)]  # a trade with price 0 in the middle of these days

    def answer(scope, start, end):
        gaps = tuple(Gap(one, one + MS, "error", "price 0") for one in broken if start <= one < end)
        if end - start == MS:
            return Batch(empty_frame("trades"), gaps)
        return replace(tape.usual(scope, start, end), gaps=gaps)

    tape.answer = answer
    assert run(tape, store, days=14).stopped == ""
    tape.asked.clear()
    report = run(tape, store, days=30)
    assert tape.windows() == [*((one, one + MS) for one in broken), *days(*range(14, 30))]
    assert (report.stopped, report.days_left, report.failed_days) == ("", 0, {})
    assert missing(store, end=D0 + 30 * DAY) == [(one, one + MS) for one in broken]


def test_three_neighbouring_days_without_an_answer_are_named(store, tape, run):
    tape.answer = fails_on(0, 3, 4, 5, scope="ETH")
    report = run(tape, store, days=20, scopes=("BTC", "ETH"))
    assert tape.windows("ETH") == days(*range(6))
    assert (report.stopped, report.failed_days) == ("failures", {"ETH": (D0 + 3 * DAY, D0 + 5 * DAY)})


@pytest.mark.parametrize(("done", "failing"), [(4, (2, 3, 5, 6)), (3, (2, 4, 5))])
def test_a_done_day_between_days_that_fail_sets_the_count_back(store, tape, run, done, failing):
    Coverage(store).mark(OPTION_TRADES, "deribit", "BTC", days(done)[0], rows=1, bytes=1, now=NOW)
    tape.answer = fails_on(*failing)
    report = run(tape, store, days=9)
    assert tape.windows() == days(*(n for n in range(9) if n != done))
    assert (report.stopped, report.failed_days) == ("", {})


@pytest.mark.parametrize("part", [(), (3,)])  # whether the part of day 3 fails too
def test_a_part_of_a_day_between_days_that_fail_sets_the_count_back(store, tape, run, part):
    for n in (0, 3):
        done = (D0 + n * DAY, D0 + (n + 1) * DAY - HOUR)
        Coverage(store).mark(OPTION_TRADES, "deribit", "BTC", done, rows=1, bytes=1, now=NOW)
    tape.answer = fails_on(0, 1, 2, *part, 4, 5)
    report = run(tape, store, days=8)
    assert (report.stopped, len(tape.asked), report.failed_days) == ("", 8, {})


def test_a_part_that_fails_beside_whole_days_that_fail_does_not_add_to_them(store, tape, run):
    Coverage(store).mark(OPTION_TRADES, "deribit", "BTC", (D0, D0 + DAY - HOUR), rows=1, bytes=1, now=NOW)
    tape.answer = fails_on(*range(20))
    report = run(tape, store, days=20)
    assert tape.windows() == [(D0 + DAY - HOUR, D0 + DAY), *days(1, 2, 3)]
    assert (report.stopped, report.failed_days) == ("failures", {"BTC": (D0 + DAY, D0 + 3 * DAY)})


@pytest.mark.parametrize("reason", ["", "empty"])
def test_any_answer_sets_the_count_of_failed_days_back(store, tape, run, reason):
    def answer(scope, start, end):
        if (start - D0) // DAY % 3 != 2:
            return failure(start, end)
        return failure(start, end, reason) if reason else None

    tape.answer = answer
    assert run(tape, store, days=12).stopped == ""
    assert len(tape.asked) == 12


def test_the_answer_of_one_scope_does_not_set_back_the_count_of_another(store, tape, run):
    tape.answer = lambda scope, start, end: failure(start, end) if scope == "BTC_USDC" else None
    report = run(tape, store, days=12, scopes=("BTC", "BTC_USDC"), max_failed_days=2)
    assert (report.stopped, tape.windows("BTC_USDC")) == ("failures", days(0, 1))


def test_a_day_with_rows_and_a_failure_is_no_failed_day(store, tape, run):
    tape.answer = lambda *window: replace(tape.usual(*window), gaps=(Gap(window[1] - HOUR, window[1], "error"),))
    assert run(tape, store, days=6, max_failed_days=1).stopped == ""


@pytest.mark.parametrize("wrong", [{"estimate_days": 0}, {"max_failed_days": 0}])
def test_a_count_below_one_is_refused(store, tape, run, wrong):
    with pytest.raises(ValueError, match="at least 1"):
        run(tape, store, **wrong)


def test_a_reversed_period_is_refused_and_one_of_no_length_asks_nothing(store, tape, run):
    with pytest.raises(SchemaError):
        run(tape, store, end=D0 - HOUR)
    assert run(tape, store, end=D0).days_done == 0
    assert tape.asked == []


# --- one window, as the recorder stores it ---


def test_a_window_is_stored_and_recorded_without_a_run(store):
    batch = Batch(trade("ETH", D0 + 5 * HOUR), (Gap(D0 + 20 * HOUR, D0 + DAY, "error", "x"),), (download(1, D0),))
    stored = store_window(store, "deribit", "ETH", (D0, D0 + DAY), batch, settled=D0 + 22 * HOUR, now=NOW)
    assert (stored.rows, stored.bytes) == (1, store.size("trades") + store.size("downloads"))
    assert stored.gaps == batch.gaps
    assert recorded(store) == [("ETH", D0 + 20 * HOUR, D0 + 22 * HOUR, "error")]
    assert missing(store, end=D0 + DAY, scope="ETH") == [(D0 + 20 * HOUR, D0 + DAY)]


# --- whether a download was begun ---


def begun(store, start=D0, end=D0 + 90 * DAY):
    return _is_begun(Coverage(store), "deribit", ("BTC", "ETH"), start, end)


def test_a_download_is_begun_when_its_first_day_is_known(store):
    record = Coverage(store)
    assert not begun(store)
    record.mark(OPTION_TRADES, "deribit", "ETH_USDC", days(0)[0], rows=1, bytes=1, now=NOW)  # another scope
    record.mark(OPTION_TRADES, "elsewhere", "BTC", days(0)[0], rows=1, bytes=1, now=NOW)
    record.mark("option_chain", "deribit", "BTC", days(0)[0], rows=1, bytes=1, now=NOW)
    record.mark_gaps(OPTION_TRADES, "deribit", "BTC", [Gap(D0 + DAY, D0 + 2 * DAY, "empty")], now=NOW)  # the next day
    assert not begun(store)
    record.mark(OPTION_TRADES, "deribit", "ETH", (D0 + 23 * HOUR, D0 + DAY), rows=1, bytes=1, now=NOW)
    assert begun(store)


@pytest.mark.parametrize("end", [D0, D0 + HOUR])
def test_a_gap_on_the_first_day_is_a_beginning_too(store, end):
    Coverage(store).mark_gaps(OPTION_TRADES, "deribit", "BTC", [Gap(D0, end, "error")], now=NOW)
    assert begun(store)
    assert not begun(store, start=D0 + 2 * HOUR)


def test_what_the_recorder_did_months_later_is_skipped_and_no_beginning(store, tape, run):
    record = Coverage(store)
    record.mark(OPTION_TRADES, "deribit", "BTC", (D0 + 80 * DAY, D0 + 89 * DAY), rows=1, bytes=1, now=NOW)
    assert not begun(store)
    report = run(tape, store, days=90)
    assert tape.windows() == days(*range(80), 89)
    assert report.days_done == 81
