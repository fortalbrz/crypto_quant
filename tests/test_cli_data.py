"""``data fetch | status | gaps | licences`` on an invented source: what they say, ask for and end with."""

from __future__ import annotations

import asyncio
import json
import shutil
import sys
from dataclasses import replace
from datetime import timedelta
from functools import partial
from types import MappingProxyType, SimpleNamespace
from typing import Any, cast

import pyarrow as pa
import pyarrow.parquet as pq
import pytest
import typer

from crypto_quant.cli import data_cmds
from crypto_quant.coverage import Coverage
from crypto_quant.errors import ConfigError, ConfigExistsError, DataNotFoundError, StorageError
from crypto_quant.fetch import FetchReport
from crypto_quant.licence import Licence
from crypto_quant.models import TABLES, Batch, Gap, empty_frame
from crypto_quant.providers import registry
from crypto_quant.storage import Store
from tests.conftest import edit, run
from tests.table_samples import filled_row
from tests.tape import ALLOWED, D0, DAY, GB, HOUR, Tape, failure, serve, trade

NOW = D0 + 3 * DAY + 20 * HOUR  # 2026-01-08 20:00
FETCH = ("data", "fetch", "--source", "deribit", "--table", "trades")
WEEK = (*FETCH, "--start", "2026-01-05")
AGAIN = "crypto-quant data fetch --source deribit --table trades --start 2026-01-05 --resume"
SCOPES = ("BTC", "BTC_USDC", "ETH", "ETH_USDC")


@pytest.fixture
def space():
    """The free bytes that the disk says it has, one after the other, the last one for ever."""
    return [1000 * GB]


@pytest.fixture
def project(project):
    """A file that allows Deribit."""
    for old, new in ALLOWED.items():
        edit(project, old, new)
    return project


@pytest.fixture
def tape():
    return Tape()


@pytest.fixture(autouse=True)
def built(monkeypatch, tape, space):
    """What was built of the source that the command line gets for Deribit."""
    return serve(monkeypatch, tape, NOW, space)


@pytest.fixture
def store(project):
    return Store(project / "data" / "store")


def lines(result):
    """The lines with something on them: a table has an empty one before and after it."""
    return [line for line in result.stdout.splitlines() if line.strip()]


def cells(line):
    return [cell.strip() for cell in line.split("|")[1:-1]]


# --- fetch ---


def test_a_fetch_without_a_gap(project, tape, store):
    result = run(*WEEK)
    assert result.exit_code == 0, result.output
    assert len(store.read("trades")) == 4 * 8
    said = lines(result)
    assert said[0] == "deribit is asked over the network"
    assert said[1].startswith("stored: 32 rows, ")
    assert said[2:] == ["days: 16 asked, 0 left; a day counts once for each scope"]
    assert "code that prints" in result.stderr
    assert "of 16 days" not in result.output  # standard error is no terminal
    assert tape.asked[-1] == ("ETH_USDC", D0 + 3 * DAY, NOW)
    asked = Coverage(store).missing("option_trades", "deribit", "ETH_USDC", (D0, NOW))
    assert asked == ((NOW - 8 * HOUR, NOW),)


def test_a_fetch_as_json(project, tape, store):
    result = run(*WEEK, "--json")
    assert result.exit_code == 0, result.output
    document = json.loads(result.stdout)
    assert document == {
        "rows": 32,
        "bytes": store.size("trades") + store.size("downloads"),
        "gaps": [],
        "days_done": 16,
        "days_left": 0,
        "stopped": "",
        "first_rows": dict.fromkeys(SCOPES, "2026-01-05T05:00:00+00:00"),
        "failed_days": {},
        "data_begins": {},
        "estimate": None,
        "continue": None,
    }
    assert "deribit is asked over the network" in result.stderr


def test_only_what_the_file_names_is_fetched(project, tape):
    edit(project, 'option_assets = ["BTC", "ETH"]', 'option_assets = ["ETH"]')
    edit(project, 'option_settlements = ["coin", "usdc"]', 'option_settlements = ["usdc"]')
    assert run(*WEEK).exit_code == 0
    assert {scope for scope, _, _ in tape.asked} == {"ETH_USDC"}


def test_gaps_give_exit_code_4_and_the_day_on_which_the_data_begins(project, tape):
    tape.born = {"BTC_USDC": D0 + 2 * DAY}
    result = run(*WEEK)
    assert result.exit_code == 4, result.output
    assert lines(result)[-2:] == [
        "BTC_USDC: the data begins on 2026-01-07; the venue gave no trade before it",
        "gaps: 2; `crypto-quant data gaps` lists them, those that touch as one",
    ]
    assert json.loads(run(*WEEK, "--resume", "--json").stdout)["data_begins"] == {}  # only a gap was asked again


def others_only(*numbers, scope="BTC_USDC"):
    """The venue answers with trades of other coins alone: no row and no gap, on these days for one scope."""

    def answer(asked, start, end):
        return Batch(empty_frame("trades")) if asked == scope and (start - D0) // DAY in numbers else None

    return answer


def test_days_with_trades_of_other_coins_only_are_before_the_data_too(project, tape):
    tape.answer = others_only(0, 1)
    result = run(*WEEK)
    assert result.exit_code == 0, result.output
    assert lines(result)[-1] == "BTC_USDC: the data begins on 2026-01-07; the venue gave no trade before it"


def test_an_empty_day_and_one_with_other_coins_are_both_before_the_data(project, tape):
    tape.born = {"BTC_USDC": D0 + 2 * DAY}
    tape.answer = others_only(1)
    assert json.loads(run(*WEEK, "--json").stdout)["data_begins"] == {"BTC_USDC": "2026-01-07"}


@pytest.mark.parametrize("day", [0, 1])
def test_a_resume_after_the_first_day_with_data_does_not_say_that_it_begins(project, tape, day):
    def killed(scope, start, end):
        if start == D0 + (day + 1) * DAY:
            raise KeyboardInterrupt
        return others_only(*range(day))(scope, start, end)

    tape.answer = killed  # BTC_USDC has data on this day, and the run ends after it
    assert run(*WEEK).exit_code != 0
    tape.answer = others_only()
    document = json.loads(run(*WEEK, "--resume", "--json").stdout)
    assert document["first_rows"]["BTC_USDC"] == (D0 + (day + 1) * DAY + 5 * HOUR).isoformat()
    assert document["data_begins"] == {}


def test_a_day_with_a_row_and_a_gap_is_not_before_the_data(project, tape):
    def answer(scope, start, end):
        if start != D0:
            return others_only(1)(scope, start, end)
        noon = start + 12 * HOUR  # one row in the morning; what is done after the gap has 0 rows on record
        return Batch(trade(scope, start + 5 * HOUR), (Gap(noon, noon + HOUR, "empty", "x"),))

    tape.answer = answer
    run(*WEEK)
    tape.answer = lambda scope, start, end: None if end - start > HOUR else failure(start, end, "empty")
    assert json.loads(run(*WEEK, "--resume", "--json").stdout)["data_begins"] == {}


def test_a_stretch_that_was_not_asked_or_has_no_count_is_not_known_to_be_empty(store):
    mark = partial(Coverage(store).mark, "option_trades", bytes=1, now=NOW)

    def begins(day):
        report = FetchReport(1, 1, (), 1, 0, "", dict.fromkeys(("BTC", "ETH"), day + HOUR), {})
        return data_cmds._begins(store, "deribit", report, D0)

    mark("deribit", "BTC", (D0, D0 + DAY), rows=0)
    mark("elsewhere", "BTC", (D0 + DAY, D0 + 2 * DAY), rows=0)
    assert begins(D0 + 2 * DAY) == {}
    mark("deribit", "BTC", (D0 + DAY, D0 + 30 * DAY), rows=0)
    assert begins(D0 + 2 * DAY) == {"BTC": D0 + 2 * DAY}
    assert begins(D0 + 28 * DAY) == {}  # the count of that stretch stands on its part in January
    mark("elsewhere", "BTC", (D0 - 9 * DAY, D0 - 8 * DAY), rows=1)
    assert begins(D0 + 2 * DAY) == {"BTC": D0 + 2 * DAY}
    mark("deribit", "BTC", (D0 - 9 * DAY, D0 - 8 * DAY), rows=1)
    assert begins(D0 + 2 * DAY) == {}  # it began before the start


@pytest.mark.parametrize(("minutes", "code"), [(2, 0), (720, 4)])
def test_a_clock_that_is_a_little_fast_gives_no_exit_code_4(project, tape, minutes, code):
    edge = NOW - 16 * HOUR + timedelta(minutes=480 - minutes)  # what a source says of the hours that can still change

    def answer(scope, start, end):
        return replace(
            tape.usual(scope, start, end), gaps=(Gap(max(start, edge), end, "empty", "x"),) if end > edge else ()
        )

    tape.answer = answer
    assert run(*WEEK).exit_code == code


def test_a_failure_before_the_first_trade_does_not_say_that_the_data_begins(project, tape):
    tape.born = dict.fromkeys(SCOPES, D0 + 2 * DAY)
    tape.answer = lambda scope, start, end: failure(start, end) if (scope, start) == ("BTC", D0) else None
    document = json.loads(run(*WEEK, "--json").stdout)
    assert document["data_begins"] == dict.fromkeys(SCOPES[1:], "2026-01-07")
    assert document["gaps"][0] == {
        "start": "2026-01-05T00:00:00+00:00",
        "end": "2026-01-06T00:00:00+00:00",
        "reason": "error",
        "detail": "status 500",
    }


def test_a_venue_that_does_not_answer_gives_exit_code_4_and_the_command_that_goes_on(project, tape):
    tape.answer = lambda scope, start, end: failure(start, end)
    result = run(*WEEK)
    assert result.exit_code == 4, result.output
    assert lines(result)[-2:] == [
        (
            "stopped: no answer for BTC on each day from 2026-01-05 to 2026-01-07. Try later, choose a later --start, "
            "or raise [recorder] max_failed_days"
        ),
        f"to go on: {AGAIN}",
    ]
    assert len(tape.asked) == 9  # two days of four scopes, and the first scope of the third day


def test_the_values_of_the_file_reach_the_run(project, tape):
    edit(project, "max_failed_days = 3", "max_failed_days = 1")
    tape.answer = lambda scope, start, end: failure(start, end)
    document = json.loads(run(*WEEK, "--json").stdout)
    assert len(tape.asked) == 1
    assert document["failed_days"] == {"BTC": ["2026-01-05", "2026-01-05"]}


def test_an_estimate_that_does_not_fit_gives_exit_code_5(project, tape, space):
    edit(project, "estimate_days = 7", "estimate_days = 2")
    space[:] = [1000 * GB] * 2 + [5 * GB]
    result = run(*WEEK)
    assert result.exit_code == 5, result.output
    assert len(tape.asked) == 8
    said = lines(result)
    assert said[1] == (
        "this download needs about 0.1 GB; 4.9 GB would stay free, and at least 5 GB must ([recorder] min_free_gb)"
    )
    assert said[2] == (
        "measured on the oldest 2 days that were loaded whole and have data: a scope whose data begins later is not in it. "
        "The free space is looked at again before each day"
    )
    assert said[-2:] == [
        "refused: after this download, less than [recorder] min_free_gb would stay free",
        f"to go on: {AGAIN}",
    ]


def test_an_estimate_as_json_leaves_the_document_alone(project, tape, space):
    edit(project, "estimate_days = 7", "estimate_days = 2")
    result = run(*WEEK, "--json")
    assert result.exit_code == 0, result.output
    document = json.loads(result.stdout)
    assert document["estimate"]["allowed"] is True
    assert document["estimate"]["bytes_free_after"] < 1000 * GB
    assert "this download needs about" in result.stderr


def test_a_full_disk_gives_exit_code_5_and_asks_for_nothing(project, tape, space):
    space[:] = [5 * GB - 1]
    result = run(*WEEK)
    assert result.exit_code == 5, result.output
    assert tape.asked == []
    assert "stopped: less than [recorder] min_free_gb is free on the disk of the store" in lines(result)


def test_a_disk_that_refuses_gives_exit_code_1(project, tape, monkeypatch):
    def refuse(path):
        raise OSError("no such disk")

    monkeypatch.setattr(shutil, "disk_usage", refuse)
    result = run(*WEEK)
    assert result.exit_code == 1
    assert "free space" in result.stderr
    assert tape.asked == []


def test_a_second_start_needs_resume(project, tape, built):
    assert run(*WEEK).exit_code == 0
    tape.asked.clear()
    built.clear()
    result = run(*WEEK)
    assert result.exit_code == 2
    assert f"add --resume: {AGAIN}" in result.stderr
    assert (tape.asked, built, result.stdout) == ([], [], "")
    assert run(*WEEK, "--resume").exit_code == 0
    assert tape.asked == [(scope, NOW - 8 * HOUR, NOW) for scope in SCOPES]


def test_resume_without_a_start_begins(project, tape):
    assert run(*WEEK, "--resume").exit_code == 0
    assert len(tape.asked) == 16


def test_what_the_recorder_did_months_later_needs_no_resume(project, tape, store):
    Coverage(store).mark("option_trades", "deribit", "BTC", (D0 + 2 * DAY, D0 + 3 * DAY), rows=1, bytes=1, now=NOW)
    assert run(*WEEK).exit_code == 0
    assert tape.windows() == [(D0, D0 + DAY), (D0 + DAY, D0 + 2 * DAY), (D0 + 3 * DAY, NOW)]


def test_a_mark_of_the_recorder_on_the_first_day_needs_resume(project, tape, store):
    Coverage(store).mark("option_trades", "deribit", "BTC", (D0 + 23 * HOUR, D0 + DAY), rows=1, bytes=1, now=NOW)
    assert run(*WEEK).exit_code == 2


def test_the_command_that_goes_on_names_the_file(project, tape, tmp_path):
    tape.answer = lambda scope, start, end: failure(start, end)
    path = tmp_path / "my config.toml"
    (project / "config.toml").rename(path)
    result = run(*WEEK, "--config", str(path))
    assert result.exit_code == 4, result.output
    assert lines(result)[-1] == (
        f'to go on: crypto-quant data fetch --source deribit --table trades --start 2026-01-05 --config "{path}" --resume'
    )


@pytest.mark.parametrize(
    ("changes", "said"),
    [
        ({"--table": "bars"}, "cannot fetch the table bars yet, only trades"),
        ({"--table": "candles"}, "there is no table 'candles'; known: instruments, "),
        ({"--source": "deribbit"}, "there is no provider 'deribbit'; known: binance, deribit, synthetic"),
        ({"--source": "binance"}, "binance does not serve the table trades; it serves instruments, venue_status"),
        ({"--source": "synthetic"}, "the synthetic world has no asset 'BTC', only USDX, AAA, "),
        ({"--start": "2026-02-30"}, "--start is a day, YYYY-MM-DD, not '2026-02-30'"),
        ({"--start": "20260105"}, "--start is a day"),
        ({"--start": "2026-01-05T00:00"}, "--start is a day"),
        ({"--start": "2026-01-09"}, "is in the future; today is 2026-01-08 in UTC"),
        ({"--start": "2026-01-08"}, "is today in UTC: the period holds no whole day yet"),
    ],
)
@pytest.mark.parametrize("dry", [(), ("--dry-run",)])
def test_wrong_use_gives_exit_code_2(changes, said, dry, project, tape):
    options = {"--source": "deribit", "--table": "trades", "--start": "2026-01-05"} | changes
    result = run("data", "fetch", *(text for pair in options.items() for text in pair), *dry, "--json")
    if dry and changes == {"--source": "synthetic"}:  # its scopes are known only when it is asked
        assert result.exit_code == 0
        return
    assert result.exit_code == 2, result.output
    assert said in result.stderr
    assert (result.stdout, tape.asked) == ("", [])


def test_a_scope_that_the_source_does_not_know_is_wrong_use(project, tape):
    def unknown(scope, start, end):
        raise DataNotFoundError("known are the scopes A and B")

    tape.answer = unknown
    result = run(*WEEK)
    assert result.exit_code == 2
    assert "known are the scopes A and B; [recorder] asks for BTC, BTC_USDC, ETH, ETH_USDC" in result.stderr


def test_a_source_that_is_no_source_of_trades_is_wrong_use(project, tape, monkeypatch):
    entry = replace(registry._BUILT_IN["deribit"], factory=lambda *_: SimpleNamespace(name="deribit", licences={}))
    monkeypatch.setattr(registry, "_BUILT_IN", MappingProxyType({**registry._BUILT_IN, "deribit": entry}))
    result = run(*WEEK)
    assert result.exit_code == 2
    assert "deribit is no source of trades" in result.stderr


def test_terms_that_are_not_accepted_give_exit_code_3(project, tape, built, store):
    edit(project, 'accept_terms = "2026-01-01"', 'accept_terms = ""')
    result = run(*WEEK)
    assert result.exit_code == 3
    assert "accept_terms" in result.stderr
    assert (built, result.stdout) == ([], "")
    assert not store.root.exists()


class Point:
    name = "other"

    def __init__(self, found):
        self.found = found

    def load(self):
        if isinstance(self.found, Exception):
            raise self.found
        sys.stdout.write("a plugin that talks\n")
        return self.found


def install(monkeypatch, found):
    monkeypatch.setattr(registry, "entry_points", lambda *, group: [Point(found)])


def test_a_plugin_that_cannot_be_loaded_gives_exit_code_3(project, monkeypatch):
    install(monkeypatch, ImportError("no such module"))
    result = run("data", "fetch", "--source", "other", "--table", "trades", "--start", "2026-01-05")
    assert result.exit_code == 3
    assert "no such module" in result.stderr


def test_a_dry_run_builds_nothing_and_says_what_is_to_be_done(project, tape, built, store):
    edit(project, 'accept_terms = "2026-01-01"', 'accept_terms = ""')
    done = (D0 + DAY, D0 + 2 * DAY)
    Coverage(store).mark("option_trades", "deribit", "BTC", done, rows=1, bytes=1, now=NOW)
    before = sorted(store.root.rglob("*"))
    result = run(*WEEK, "--dry-run")
    assert result.exit_code == 0, result.output
    assert (built, tape.asked, sorted(store.root.rglob("*"))) == ([], [], before)
    said = lines(result)
    first, second = said[2:4]
    assert cells(first) == [
        "BTC", "2026-01-05T00:00:00+00:00", "2026-01-06T00:00:00+00:00",
    ]  # fmt: skip
    assert "2026-01-07T00:00:00+00:00 | 2026-01-08T20:00:00+00:00" in second
    assert said[-7:-3] == [
        "BTC: 3 days are missing, whole or in part",
        "BTC_USDC: 4 days are missing, whole or in part",
        "ETH: 4 days are missing, whole or in part",
        "ETH_USDC: 4 days are missing, whole or in part",
    ]
    assert said[-3] == "nothing was asked for"
    assert said[-2].startswith("still to be done: deribit has terms that are not accepted")
    assert said[-1] == f"to load them: {AGAIN.removesuffix(' --resume')}"


def test_a_dry_run_as_json(project, tape):
    run(*WEEK)
    tape.asked.clear()
    result = run(*WEEK, "--dry-run", "--json")
    assert result.exit_code == 0, result.output
    left = {"days": 1, "missing": [{"start": "2026-01-08T12:00:00+00:00", "end": "2026-01-08T20:00:00+00:00"}]}
    assert json.loads(result.stdout) == {"scopes": dict.fromkeys(SCOPES, left), "to_do": None, "command": AGAIN}
    assert tape.asked == []


def test_progress_is_one_line_on_a_terminal(project, tape, monkeypatch, capfd, space):
    edit(project, "estimate_days = 7", "estimate_days = 2")
    space[:] = [1000 * GB] * 2 + [5 * GB]
    monkeypatch.setattr(sys.stderr, "isatty", lambda: True)
    with pytest.raises(SystemExit):
        data_cmds.app([*WEEK])
    assert capfd.readouterr().err.replace("\r\n", "\n").endswith("\r7 of 16 days\r8 of 16 days\n")


# --- status ---


def test_status(project, store):
    rows = filled_row("trades")
    store.append("trades", rows)
    (path,) = store.append("trades", rows)
    result = run("data", "status", "--json")
    assert result.exit_code == 0, result.output
    document = json.loads(result.stdout)
    assert list(document) == list(TABLES)
    stamp = rows["period_end"].iloc[0].isoformat()
    size = store.size("trades")
    assert document["trades"] == {
        "rows": 2, "first": stamp, "last": stamp, "bytes": size, "unreadable_footers": [],
    }  # fmt: skip
    assert document["bars"] == {"rows": 0, "first": None, "last": None, "bytes": 0, "unreadable_footers": []}
    path.write_bytes(b"cut")
    result = run("data", "status")
    said = lines(result)
    assert cells(said[0]) == [
        "table", "rows", "first day", "last day", "bytes", "unreadable footers",
    ]  # fmt: skip
    day = stamp[:10]
    assert cells(said[2]) == [
        "trades", "1", day, day, str(store.size("trades")), "1",
    ]  # fmt: skip
    assert "a row that was stored twice counts twice" in said[3]
    assert "only the end of each file was read" in said[4]
    assert said[5] == f"unreadable footer: {path}"
    assert len(said) == 6


def test_a_file_whose_footer_holds_an_impossible_stamp_is_named(project, store):
    (path,) = store.append("trades", filled_row("trades"))
    rows = pq.ParquetFile(path).read()
    at = rows.schema.names.index("period_end")
    far = pa.array([2**62], pa.int64()).cast(rows.schema.field(at).type)
    pq.write_table(rows.set_column(at, rows.schema.field(at), far), path)
    result = run("data", "status")
    assert result.exit_code == 0, result.output
    assert lines(result)[-1] == f"unreadable footer: {path}"
    result = run("data", "licences", "--json")
    assert result.exit_code == 0, result.output


def test_status_of_an_empty_store(project, store):
    result = run("data", "status")
    assert result.exit_code == 0
    assert lines(result) == [f"nothing is stored in {store.root}"]


# --- gaps ---


def test_gaps(project, store):
    record = Coverage(store)
    record.mark_gaps("option_trades", "deribit", "BTC", [Gap(D0, D0 + DAY, "error", "status 500")], now=NOW)
    record.mark_gaps(
        "option_chain",
        "deribit",
        "ETH",
        [Gap(D0, D0 + HOUR, "missed", "https://example.invalid/x?key=sesame")],
        now=NOW,
    )
    result = run("data", "gaps", "--json")
    assert result.exit_code == 0, result.output
    chain, trades = json.loads(result.stdout)
    assert trades == {
        "item": "option_trades",
        "venue": "deribit",
        "scope": "BTC",
        "start": "2026-01-05T00:00:00+00:00",
        "end": "2026-01-06T00:00:00+00:00",
        "reason": "error",
        "detail": "error: status 500",
        "asked_at": NOW.isoformat(),
    }
    assert chain["detail"] == "missed: https://example.invalid/x"
    result = run("data", "gaps", "--item", "option_trades")
    assert len(lines(result)) == 3
    assert "status 500" in lines(result)[2]


def test_no_gaps(project):
    assert lines(run("data", "gaps")) == ["no gap is recorded"]
    assert lines(run("data", "gaps", "--item", "x")) == ["no gap is recorded for the item 'x'"]
    assert json.loads(run("data", "gaps", "--json").stdout) == []


# --- licences ---


def test_licences(project, store, monkeypatch):
    licence = Licence(storage="allowed", terms_url="https://example.invalid/terms", read_on=D0.date())
    entry = replace(registry._BUILT_IN["deribit"], licences={"api": licence})
    install(monkeypatch, entry)
    store.append("trades", filled_row("trades").assign(venue="deribit", instrument_id="deribit:perp:BTC-PERPETUAL"))
    Coverage(store).mark_gaps("x", "binance", "BTC", [Gap(D0, D0 + DAY, "error")], now=NOW)  # it gave no row
    result = run("data", "licences", "--json")
    assert result.exit_code == 0, result.output
    rows = {row["source"]: row for row in json.loads(result.stdout)}
    assert list(rows) == ["synthetic:world", "binance:rest", "binance:archive", "deribit:rest", "other:api"]
    built_in = registry._BUILT_IN["deribit"].licences["rest"]
    assert rows["deribit:rest"] == {
        "source": "deribit:rest",
        "storage": built_in.storage,
        "retention": built_in.retention,
        "automated": built_in.automated,
        "stored": True,
        "terms": built_in.terms_url,
    }
    assert [row["stored"] for row in rows.values()] == [False, False, False, True, None]
    result = run("data", "licences")
    assert "a plugin that talks" in result.stderr
    assert "| not known |" in lines(result)[6]
    assert lines(result)[-1].startswith("stored: whether the store holds rows of the venue")


# --- the text of somebody else ---

SECRET = "sesame-4711-opens"  # invented
OTHER = ("data", "fetch", "--source", "other", "--table", "trades", "--start", "2026-01-05")


@pytest.fixture
def secret(project):
    """A secret in the ``.env`` file beside the configuration."""
    (project / ".env").write_text(f"SOME_API_KEY={SECRET}\n", encoding="utf-8")
    return SECRET


def hidden(result, caplog, *, code=1):
    """What the command said, after a look for the secret and for an error that would end in a traceback."""
    said = result.stdout + result.stderr + caplog.text
    assert SECRET not in said
    assert "***" in said
    assert result.exception is None or isinstance(result.exception, SystemExit)
    assert result.exit_code == code, result.output
    return said


def deribit(monkeypatch, **changes):
    entry = replace(registry._BUILT_IN["deribit"], **changes)
    monkeypatch.setattr(registry, "_BUILT_IN", MappingProxyType({**registry._BUILT_IN, "deribit": entry}))
    return entry


class MuteError(Exception):
    """Its text cannot be read."""

    def __str__(self) -> str:
        """Raise, as a broken class of somebody else may."""
        raise RuntimeError(SECRET)


RAISED = [
    (RuntimeError, 1),
    (SystemExit, 1),
    (StorageError, 1),
    (typer.Exit, 1),
    (asyncio.CancelledError, 1),
    (ConfigError, 3),
    (ConfigExistsError, 3),
]


@pytest.mark.parametrize(("kind", "code"), [*RAISED, (DataNotFoundError, 2)])
def test_what_a_source_raises_is_cleaned_and_ends_in_a_message(project, tape, secret, caplog, kind, code):
    def answer(scope, start, end):
        if start > D0:
            raise kind(f"refused: {SECRET}")

    tape.answer = answer
    result = run(*WEEK)
    hidden(result, caplog, code=code)
    assert "error: " in result.stderr
    assert "refused: ***" in result.stderr or kind is typer.Exit  # its text is a number
    assert len(tape.asked) == 5


@pytest.mark.parametrize(("kind", "code"), [*RAISED, (DataNotFoundError, 1)])
def test_what_a_factory_raises_is_cleaned_and_ends_in_a_message(project, secret, caplog, monkeypatch, kind, code):
    def factory(table, env, limits):
        raise kind(f"refused: {SECRET}")

    deribit(monkeypatch, factory=factory)
    result = run(*WEEK)
    assert "error: " in result.stderr
    hidden(result, caplog, code=code)


def test_an_error_whose_text_cannot_be_read_ends_in_a_message(project, tape, secret):
    def answer(scope, start, end):
        raise MuteError

    tape.answer = answer
    result = run(*WEEK)
    assert (result.exit_code, SECRET in result.output) == (1, False)
    assert "MuteError" in result.stderr


@pytest.mark.parametrize("where", ["factory", "trades"])
def test_ctrl_c_passes(project, tape, monkeypatch, where):
    def stop(*_):
        raise KeyboardInterrupt

    if where == "factory":
        deribit(monkeypatch, factory=stop)
    tape.answer = stop
    result = run(*WEEK)
    assert "error: " not in result.stderr
    assert result.exit_code == 130


def test_a_refusal_of_the_store_keeps_its_message(project, tape, monkeypatch, secret):
    def refuse(self, table, frame):
        raise StorageError("cannot write /data/store?x: the disk is full")

    monkeypatch.setattr(Store, "append", refuse)
    result = run(*WEEK)
    assert result.exit_code == 1
    assert result.stderr.splitlines()[-1] == "error: cannot write /data/store?x: the disk is full"


def test_rows_that_the_store_refuses_are_named_without_a_secret(project, tape, secret, caplog):
    tape.answer = lambda scope, start, end: Batch(trade(scope, start).assign(venue=SECRET, instrument_id=f"{SECRET}:x"))
    assert "not a venue: '***'" in hidden(run(*WEEK), caplog)


@pytest.mark.parametrize("options", [(), ("--json",)])
def test_the_text_of_a_gap_is_cleaned(project, tape, secret, caplog, options):
    said = f"status 401 for {SECRET}"
    tape.answer = lambda scope, start, end: Batch(empty_frame("trades"), (Gap(start, end, "error", said),))
    result = run(*WEEK, *options)
    assert SECRET not in result.output + caplog.text
    assert result.exit_code == 4
    if options:
        assert json.loads(result.stdout)["gaps"][0]["detail"] == "status 401 for ***"
        hidden(result, caplog, code=4)
    for more in options, ("--item", "option_trades", *options):
        hidden(run("data", "gaps", *more), caplog, code=0)


def test_the_reason_of_a_gap_is_cleaned(project, tape, secret, caplog):
    reason = cast("Any", SECRET)  # nothing checks it when a gap is made
    tape.answer = lambda scope, start, end: Batch(empty_frame("trades"), (Gap(start, end, reason),))
    assert json.loads(run(*WEEK, "--json").stdout)["gaps"][0]["reason"] == "***"


def test_a_source_whose_name_cannot_be_read_ends_in_a_message(project, secret, caplog, monkeypatch):
    def refuse(self):
        raise RuntimeError(SECRET)

    nameless = type("Nameless", (Tape,), {"name": property(refuse)})
    deribit(monkeypatch, factory=lambda *_: nameless())
    hidden(run(*WEEK), caplog)


def test_a_source_with_another_name_than_its_entry_is_refused_before_it_is_asked(project, tape, secret, caplog, store):
    tape.name = f"deribit {SECRET}"
    result = run(*WEEK)
    assert "the source of 'deribit' calls itself 'deribit ***'" in hidden(result, caplog, code=3)
    assert (tape.asked, store.root.exists()) == ([], False)


@pytest.mark.parametrize("dry", [(), ("--dry-run",)])
def test_a_plugin_that_cannot_be_loaded_is_named_without_a_secret(project, secret, caplog, monkeypatch, dry):
    install(monkeypatch, ImportError(f"no key {SECRET}"))
    assert "no key ***" in hidden(run(*OTHER, *dry), caplog, code=3)


class Odd(dict):
    """A mapping of a plugin that raises when it is read."""

    def items(self):
        raise RuntimeError(SECRET)

    values = items


@pytest.mark.parametrize("dry", [(), ("--dry-run",)])
def test_keys_of_a_plugin_that_cannot_be_read_end_in_a_message(project, secret, caplog, monkeypatch, dry):
    install(monkeypatch, replace(registry._BUILT_IN["deribit"], keys=Odd(a=1)))
    hidden(run(*OTHER, *dry), caplog)


@pytest.mark.parametrize("dry", [(), ("--dry-run",)])
def test_the_tables_of_a_plugin_are_cleaned(project, secret, caplog, monkeypatch, dry):
    install(monkeypatch, replace(registry._BUILT_IN["deribit"], tables=("bars", SECRET)))
    assert "other does not serve the table trades; it serves bars, ***" in hidden(run(*OTHER, *dry), caplog, code=2)


@pytest.mark.parametrize("tables", [None, "trades", (1, "trades"), 5])
def test_tables_of_a_plugin_that_are_no_names_end_in_a_message(project, monkeypatch, tables):
    install(monkeypatch, replace(registry._BUILT_IN["deribit"], tables=tables))
    result = run(*OTHER)
    assert result.exit_code == 3, result.output
    assert "the provider 'other' is broken: its tables are not a list of names" in result.stderr


@pytest.mark.parametrize("options", [(), ("--json",)])
def test_licences_name_a_plugin_that_cannot_be_loaded_without_a_secret(project, secret, caplog, monkeypatch, options):
    install(monkeypatch, ImportError(f"no key {SECRET}"))
    result = run("data", "licences", *options)
    assert "error: plugin 'other': it cannot be loaded: ImportError: no key ***" in result.stderr
    hidden(result, caplog, code=0)
    assert "deribit:rest" in result.stdout


def test_a_plugin_that_the_file_names_is_reported_once(project, secret, caplog, monkeypatch):
    path = project / "config.toml"
    path.write_text(path.read_text(encoding="utf-8") + "\n[providers.other]\nenabled = true\n", encoding="utf-8")
    install(monkeypatch, ImportError(f"no key {SECRET}"))
    result = run("data", "licences")
    assert hidden(result, caplog, code=0).count("no key ***") == 1  # by the loading of the file, in the log


@pytest.mark.parametrize("field", ["terms_url", "family"])  # a Licence checks the other texts
def test_each_text_of_a_licence_is_cleaned(project, secret, caplog, monkeypatch, field):
    address = "https://example.invalid/terms/" + (SECRET if field == "terms_url" else "")
    licence = Licence(storage="allowed", terms_url=address, read_on=D0.date())
    family = SECRET if field == "family" else "api"
    install(monkeypatch, replace(registry._BUILT_IN["deribit"], licences={family: licence}))
    for options in (), ("--json",):
        hidden(run("data", "licences", *options), caplog, code=0)


def test_licences_that_cannot_be_read_do_not_stop_the_list(project, secret, caplog, monkeypatch):
    install(monkeypatch, replace(registry._BUILT_IN["deribit"], licences=Odd(a=1)))
    result = run("data", "licences")
    assert "plugin 'other': " in hidden(result, caplog, code=0)
    assert "deribit:rest" in result.stdout


# --- all of them ---


@pytest.mark.parametrize("command", [WEEK, ("data", "status"), ("data", "gaps"), ("data", "licences")])
def test_without_a_file_the_exit_code_is_3(command, empty_folder):
    result = run(*command)
    assert (result.exit_code, result.stdout) == (3, "")


@pytest.mark.parametrize("command", [WEEK, ("data", "status"), ("data", "gaps"), ("data", "licences")])
def test_the_file_can_be_named(command, project, tape, tmp_path):
    path = tmp_path / "other.toml"
    (project / "config.toml").rename(path)
    result = run(*command, "--config", str(path), "--json")
    assert result.exit_code == 0, result.output
    json.loads(result.stdout)
