"""``data fetch | status | gaps | licences`` on an invented source: what they say, ask for and end with."""

from __future__ import annotations

import json
import shutil
import sys
from dataclasses import replace
from types import MappingProxyType, SimpleNamespace

import pytest

from crypto_quant.cli import data_cmds
from crypto_quant.coverage import Coverage
from crypto_quant.errors import DataNotFoundError
from crypto_quant.licence import Licence
from crypto_quant.models import TABLES, Gap
from crypto_quant.providers import registry
from crypto_quant.storage import Store
from tests.conftest import edit, run
from tests.table_samples import filled_row
from tests.tape import ALLOWED, D0, DAY, GB, HOUR, Tape, failure, serve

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
        "stopped: no answer on [recorder] max_failed_days days in a row",
        f"to go on: {AGAIN}",
    ]
    assert len(tape.asked) == 9  # two days of four scopes, and the first scope of the third day


def test_the_values_of_the_file_reach_the_run(project, tape):
    edit(project, "max_failed_days = 3", "max_failed_days = 1")
    tape.answer = lambda scope, start, end: failure(start, end)
    run(*WEEK)
    assert len(tape.asked) == 1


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
        "measured on the oldest 2 days that have data: a scope whose data begins later is not in it. "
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
