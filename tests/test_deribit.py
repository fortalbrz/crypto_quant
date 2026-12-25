"""The Deribit provider on invented answers. Nothing is sent."""

from __future__ import annotations

import json
import logging
import tomllib
from collections.abc import Mapping
from dataclasses import asdict, replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from types import MappingProxyType
from unittest.mock import ANY

import pandas as pd
import pytest

from crypto_quant.config.loader import Settings, load_settings, profile_text
from crypto_quant.config.secrets import Env
from crypto_quant.coverage import Coverage
from crypto_quant.errors import DataNotFoundError, ProviderDisabledError, SchemaError
from crypto_quant.fetch import fetch_trades, store_window
from crypto_quant.models import Gap
from crypto_quant.providers import registry
from crypto_quant.providers._http import Http
from crypto_quant.providers.base import OptionChainSource, Probe, TradeSource
from crypto_quant.providers.deribit import BLOCK_DELAY, DeribitProvider, option_scopes, parse_option
from crypto_quant.providers.registry import build
from crypto_quant.storage import Store
from crypto_quant.testing.data import data_checks, run_checks
from tests.config_samples import SHIPPED
from tests.conftest import edit
from tests.payloads import (
    CHAIN,
    HISTORY_HOST,
    INDEX,
    START,
    TRADES as TRADE_METHOD,
    WWW_HOST,
    Clock,
    Venue,
    millis,
    option_summary,
    option_trade,
)

HOUR = timedelta(hours=1)
T = START
END = START - HOUR
BEGIN = START - timedelta(hours=21)
BOTH = (WWW_HOST, HISTORY_HOST)


def provider(venue: Venue, **limits) -> DeribitProvider:
    clock = venue.clock
    unpaced = replace(SHIPPED, requests_per_second=1e9, retries=0, **limits)
    www, history = (
        Http(
            clock,
            unpaced,
            session=venue.session(host),
            sleep=clock.sleep,
            timer=lambda: clock.passed,
            terms_version="v",
        )
        for host in BOTH
    )
    return DeribitProvider(www, history)


def venue(**parts) -> Venue:
    return Venue(Clock(), **parts)


def chain(rows=None, *, index=50_000.0, usdc=None, asset="BTC"):
    made = venue(
        chains={asset: [option_summary()] if rows is None else rows, "USDC": usdc or []},
        index={f"{asset.lower()}_usd": index},
    )
    return provider(made).settling_in(("coin",) if usdc is None else ("coin", "usdc")).option_chain(asset)


def at(hours_before_end: float = 0, ms: int = 0) -> int:
    return millis(END - hours_before_end * HOUR) + ms


def trades(rows, start=BEGIN, end=END, scope="BTC", **parts):
    return provider(venue(trades=rows, **parts)).trades(scope, start, end)


def test_option_name():
    expiry = datetime(2027, 1, 5, 8, tzinfo=UTC)
    assert parse_option("BTC-5JAN27-100000-C") == ("BTC", expiry, Decimal(100000), "C", "coin")
    assert parse_option("ETH_USDC-25DEC26-3000-P") == (
        "ETH",
        datetime(2026, 12, 25, 8, tzinfo=UTC),
        Decimal(3000),
        "P",
        "usdc",
    )
    named = parse_option("BTC_USDC-5JAN27-100000-C")
    assert (named.coin, named.expiry, named.strike, named.option_type, named.settlement) == (
        "BTC",
        expiry,
        Decimal(100000),
        "C",
        "usdc",
    )


@pytest.mark.parametrize(
    "bad",
    [
        "BTC-PERPETUAL",
        "BTC-5JAN27-1-X",
        "BTC-31FEB27-100-C",
        "BTC-5JAN27-0-C",
        "BTC-5XXX27-100-C",
        "BTC-5JAN27-100-C ",
        "BTC_USDT-5JAN27-100-C",
        "BTC-5JAN27-" + "9" * 50 + "-C",
        "BTC-\u0665JAN27-100-C",
        "",
        None,
    ],
)
def test_a_name_that_is_no_option(bad):
    with pytest.raises(SchemaError):
        parse_option(bad)


def test_chain_units_and_times():
    batch = chain()
    row = batch.frame.iloc[0]
    assert (row.instrument_id, row.venue, row.source) == (
        "deribit:option:BTC-5JAN27-100000-C",
        "deribit",
        "deribit:rest",
    )
    assert (row.bid, row.ask, row.mark, row.forward) == (0.011, 0.013, 0.012, 50_100.0)
    assert (row.mark_iv, row.price_unit, row.oi_base, row.index_price) == (pytest.approx(0.58), "BTC", 12.0, 50_000.0)
    assert (row.period_end, row.available_at, row.oi_period_end, row.pit) == (T, T, T - 8 * HOUR, "seen")
    assert (row.first_seen_at, row.retrieved_at) == (T, T)
    assert row[["bid_iv", "ask_iv", "delta", "gamma", "vega", "theta"]].isna().all()
    assert row.greeks_source == "none"
    assert batch.gaps == ()
    assert [(d.url.rsplit("/", 1)[1], d.rows, d.terms_version) for d in batch.downloads] == [
        (INDEX, 1, "v"),
        (CHAIN, 1, "v"),
    ]


@pytest.mark.parametrize("empty", [None, 0.0])
def test_a_zero_or_missing_quote_is_missing(empty):
    row = chain([option_summary(bid_price=empty, ask_price=empty, mark_iv=empty)]).frame.iloc[0]
    assert row[["bid", "ask", "mark_iv"]].isna().all()
    assert (row.mark, row.oi_base) == (0.012, 12.0)


@pytest.mark.parametrize(("asset", "name"), [("BTC", "btc_usd"), ("ETH", "eth_usd")])
def test_the_requests_of_the_chain(asset, name):
    made = venue(chains={asset: [option_summary(f"{asset}-5JAN27-100-C")], "USDC": []})
    batch = provider(made).option_chain(asset)
    assert made.asked == [
        (WWW_HOST, INDEX, {"index_name": name}),
        (WWW_HOST, CHAIN, {"currency": asset, "kind": "option"}),
        (WWW_HOST, CHAIN, {"currency": "USDC", "kind": "option"}),
    ]
    assert list(batch.frame.index_price) == [made.index[name]]


def test_an_asset_without_an_index_is_refused_before_any_request():
    made = venue()
    with pytest.raises(DataNotFoundError, match="SOL"):
        provider(made).option_chain("SOL")
    assert made.asked == []


@pytest.mark.parametrize("answer", [(500, {}), (200, {"result": {}}), (200, {"result": {"index_price": "50"}})])
def test_without_the_index_the_chain_is_kept(answer):
    made = venue()
    made.fail[WWW_HOST, INDEX] = answer
    batch = provider(made).option_chain("BTC")
    assert len(batch.frame) == 1
    assert batch.frame.index_price.isna().all()
    (gap,) = [gap for gap in batch.gaps if INDEX in gap.detail]
    assert (gap.reason, gap.start, gap.end) == ("error", T, T)
    assert gap.detail.startswith("index btc_usd: ")  # "BTC: " names the half of the coin


@pytest.mark.parametrize("status", [200, 400])
def test_an_error_inside_a_200_is_a_gap(status):
    made = venue()
    error = {"error": {"code": 10_028, "message": "secret words", "data": {"reason": "more words"}}}
    made.fail[WWW_HOST, CHAIN] = (status, error)
    batch = provider(made).settling_in(("coin",)).option_chain("BTC")
    assert len(batch.frame) == 0
    (gap,) = batch.gaps
    assert gap.reason == "error"
    assert gap.detail == f"BTC: GET {WWW_HOST}/api/v2/public/{CHAIN}: status {status}, error 10028"


@pytest.mark.parametrize(
    ("answer", "reason"),
    [
        ((200, {"result": []}), "empty"),
        ((200, {"result": {}}), "error"),
        ((200, {}), "error"),
        ((200, []), "error"),
        ((200, {"result": None}), "error"),
        ((451, {}), "geo"),
        ((200, {"error": {"code": "1E+999999999999999"}}), "error"),
        ((200, {"error": "\ud800"}), "error"),
    ],
)
def test_a_chain_that_gives_nothing_is_a_gap(answer, reason):
    made = venue()
    made.fail[WWW_HOST, CHAIN] = answer
    batch = provider(made).settling_in(("coin",)).option_chain("BTC")
    assert len(batch.frame) == 0
    (gap,) = batch.gaps
    assert (gap.reason, gap.start, gap.end) == (reason, T, T)
    assert gap.detail.startswith("BTC: GET ")


def test_a_number_with_an_absurd_exponent_leaves_out_its_row_only():
    made = venue()
    rows = b'[{"instrument_name": "BTC-6JAN27-100-C", "mark_iv": 1E+999999999999999},'
    rows += b'{"instrument_name": "BTC-5JAN27-100000-C"}]'
    made.fail[WWW_HOST, CHAIN] = (200, b'{"result": ' + rows + b"}")
    batch = provider(made).settling_in(("coin",)).option_chain("BTC")
    assert list(batch.frame.instrument_id) == ["deribit:option:BTC-5JAN27-100000-C"]
    assert len(batch.gaps) == 1


def test_a_retired_history_and_a_last_day_without_a_trade_are_two_gaps():
    made = venue()
    made.fail[HISTORY_HOST, TRADE_METHOD] = (404, {})
    batch = provider(made).trades("BTC", OLD_START, START)
    assert batch.gaps == (Gap(OLD_START, CUT, "retired", ANY), Gap(CUT, START, "empty", ANY))


def test_an_empty_chain_is_a_gap():
    batch = chain([])
    assert len(batch.frame) == 0
    (gap,) = batch.gaps
    assert gap.reason == "empty"


def test_a_half_that_holds_other_coins_only_is_an_empty_gap():
    made = venue(chains={"USDC": [option_summary("SOL_USDC-5JAN27-100-C")]})
    batch = provider(made).settling_in(("usdc",)).option_chain("BTC")
    (gap,) = batch.gaps
    assert (len(batch.frame), gap.reason, gap.start, gap.end) == (0, "empty", T, T)
    assert gap.detail.startswith("BTC_USDC: ")


def test_the_index_is_known_when_a_row_is():
    made = venue(chains={"BTC": [option_summary()], "USDC": [option_summary("BTC_USDC-5JAN27-100000-C")]})
    made.lag = 1.0
    batch = provider(made).option_chain("BTC")
    second = timedelta(seconds=1)
    assert [method for _, method, _ in made.asked] == [INDEX, CHAIN, CHAIN]
    assert list(batch.frame.available_at) == [START + 2 * second, START + 3 * second]


def test_the_usdc_half():
    other = [option_summary("SOL_USDC-5JAN27-100-C"), option_summary("XRP_USDC-5JAN27-0d6-C")]
    mine = option_summary("BTC_USDC-5JAN27-100000-C", bid_price=700.0, mark_iv=40.0)
    batch = chain(usdc=[*other, mine])
    rows = batch.frame.set_index("instrument_id")
    assert list(rows.index) == ["deribit:option:BTC-5JAN27-100000-C", "deribit:option:BTC_USDC-5JAN27-100000-C"]
    assert list(rows.price_unit) == ["BTC", "USDC"]
    assert list(rows.bid) == [0.011, 700.0]
    assert list(rows.mark_iv) == [pytest.approx(0.58), pytest.approx(0.4)]
    assert batch.gaps == ()


@pytest.mark.parametrize(
    ("settlements", "currencies"),
    [(("coin",), ["BTC"]), (("usdc",), ["USDC"]), (("usdc", "coin"), ["BTC", "USDC"]), (["coin", "coin"], ["BTC"])],
)
def test_the_settlements_asked_for(settlements, currencies):
    made = venue(chains={"BTC": [option_summary()], "USDC": [option_summary("BTC_USDC-5JAN27-100000-C")]})
    batch = provider(made).settling_in(settlements).option_chain("BTC")
    assert [query["currency"] for _, method, query in made.asked if method == CHAIN] == currencies
    assert [method for _, method, _ in made.asked].count(INDEX) == 1
    assert len(batch.frame) == len(currencies)


@pytest.mark.parametrize("wrong", [(), ("coins",), ("coin", "USDC"), "coin"])
def test_settlements_nobody_knows_are_refused(wrong):
    with pytest.raises(ValueError, match="settlements"):
        provider(venue()).settling_in(wrong)


def test_settling_in_leaves_the_provider_as_it_was():
    made = venue()
    full = provider(made)
    full.settling_in(("usdc",))
    full.option_chain("BTC")
    assert [query["currency"] for _, method, query in made.asked if method == CHAIN] == ["BTC", "USDC"]


@pytest.mark.parametrize(("broken", "kept"), [("BTC", "BTC_USDC-"), ("USDC", "BTC-")])
def test_one_half_of_the_chain_fails_and_the_other_is_kept(broken, kept):
    made = venue(chains={"BTC": [option_summary()], "USDC": [option_summary("BTC_USDC-5JAN27-100000-C")]})
    made.fail[WWW_HOST, CHAIN] = lambda query: (500, {}) if query["currency"] == broken else None
    batch = provider(made).option_chain("BTC")
    (name,) = batch.frame.instrument_id
    assert kept in name
    (gap,) = batch.gaps
    assert gap.detail.startswith("BTC: " if broken == "BTC" else "BTC_USDC: ")


def test_an_unknown_name_is_left_out_with_a_warning(caplog):
    rows = [option_summary("BTC-PERPETUAL"), option_summary(), option_summary("BTC-WHAT")]
    batch = chain(rows)
    assert list(batch.frame.instrument_id) == ["deribit:option:BTC-5JAN27-100000-C"]
    assert batch.gaps == ()
    (record,) = caplog.records
    assert record.levelno == logging.WARNING
    assert ("BTC-PERPETUAL" in caplog.text, "BTC-WHAT" in caplog.text) == (True, True)

    caplog.clear()
    batch = trades([option_trade(1, at(2), "BTC-PERPETUAL"), option_trade(2, at(2))])
    assert list(batch.frame.venue_trade_id) == ["T2"]
    assert batch.gaps == ()
    assert "BTC-PERPETUAL" in caplog.text
    assert len(caplog.records) == 1


def test_a_long_list_of_unknown_names_is_cut_with_its_count(caplog):
    chain([option_summary(f"BTC-X{n}") for n in range(25)] + [option_summary()])
    (record,) = caplog.records
    assert "and 15 more" in record.getMessage()


def test_a_name_that_is_listed_twice_gives_one_row_and_one_warning(caplog):
    batch = chain([option_summary(), option_summary(bid_price=0.5)])
    assert list(batch.frame.bid) == [0.5]
    (record,) = caplog.records
    assert "BTC-5JAN27-100000-C" in record.getMessage()


SURROGATE = "\ud800"


@pytest.mark.parametrize(
    "broken",
    [
        None,
        7,
        {"instrument_name": None},
        {"instrument_name": 7},
        option_summary("BTC-6JAN27-100-C", bid_price="0.01"),
        option_summary("BTC-6JAN27-100-C", ask_price=10**400),
        option_summary("BTC-6JAN27-100-C", mark_iv=True),
        option_summary("BTC-6JAN27-100-C", open_interest=-1.0),
        option_summary("BTC-6JAN27-100-C", mark_price=[1]),
    ],
)
def test_a_row_of_the_chain_that_cannot_be_read_is_a_gap_and_the_others_stay(broken, caplog):
    batch = chain([broken, option_summary()])
    assert list(batch.frame.instrument_id) == ["deribit:option:BTC-5JAN27-100000-C"]
    (gap,) = batch.gaps
    assert (gap.reason, gap.start, gap.end) == ("error", T, T)
    assert "1 rows cannot be read" in gap.detail
    assert len(caplog.records) == 1


def test_a_surrogate_in_a_name_is_no_row_and_no_exception():
    batch = chain([option_summary(f"BTC-{SURROGATE}"), option_summary()])
    assert len(batch.frame) == 1


@pytest.mark.parametrize(("seconds", "warned"), [(59, 0), (61, 1), (-61, 1)])
def test_a_clock_that_differs_is_warned_about_once(seconds, warned, caplog):
    made = venue()
    made.clock_error = timedelta(seconds=seconds)
    provider(made).option_chain("BTC")
    assert len([r for r in caplog.records if "clock of the venue differs" in r.getMessage()]) == warned
    caplog.clear()
    made.trades = [option_trade(n, at(2, n)) for n in range(1500)]
    provider(made).trades("BTC", BEGIN, END)
    assert len([r for r in caplog.records if "clock of the venue differs" in r.getMessage()]) == warned


def test_the_clock_warning_takes_its_seconds_from_the_limits(caplog):
    made = venue()
    made.clock_error = timedelta(seconds=10)
    provider(made, clock_warn_s=5).option_chain("BTC")
    assert "clock" in caplog.text


@pytest.mark.parametrize("sent", [None, "soon", 10**400, True])
def test_an_odd_time_of_the_answer_is_no_exception(sent):
    made = venue()
    made.fail[WWW_HOST, CHAIN] = (200, {"result": [option_summary()], "usOut": sent})
    assert len(provider(made).option_chain("BTC").frame) == 1


def test_the_trades_request():
    made = venue(trades=[option_trade(1, at(2))])
    provider(made).trades("BTC", BEGIN, END)
    assert made.asked == [
        (
            WWW_HOST,
            TRADE_METHOD,
            {
                "currency": "BTC",
                "kind": "option",
                "start_timestamp": str(millis(BEGIN)),
                "end_timestamp": str(millis(END)),
                "count": "1000",
                "sorting": "asc",
            },
        )
    ]


@pytest.mark.parametrize(("scope", "currency"), [("ETH", "ETH"), ("BTC_USDC", "USDC"), ("ETH_USDC", "USDC")])
def test_the_currency_of_a_scope(scope, currency):
    made = venue()
    provider(made).trades(scope, BEGIN, END)
    assert [query["currency"] for _, _, query in made.asked] == [currency]


@pytest.mark.parametrize("scope", ["SOL", "btc", "BTC_USDT", "BTC-5JAN27-100000-C", ""])
def test_an_unknown_scope_is_refused_before_any_request(scope):
    made = venue()
    with pytest.raises(DataNotFoundError):
        provider(made).trades(scope, BEGIN, END)
    assert made.asked == []


def test_the_scopes_of_coins_and_settlements_are_those_that_trades_knows():
    scopes = option_scopes(["BTC", "ETH"], ["coin", "usdc"])
    assert scopes == ("BTC", "BTC_USDC", "ETH", "ETH_USDC")
    assert option_scopes(("ETH",), ("usdc",)) == ("ETH_USDC",)
    made = provider(venue())
    for scope in scopes:
        assert made.trades(scope, BEGIN, BEGIN).gaps == ()  # known: no DataNotFoundError


@pytest.mark.parametrize("wrong", [(["SOL"], ["coin"]), (["BTC"], ["usdt"]), (["btc"], ["coin"])])
def test_the_scopes_of_something_unknown_are_refused(wrong):
    with pytest.raises(ValueError, match="known"):
        option_scopes(*wrong)


def test_a_block_trade_is_late_by_the_public_delay():
    (row,) = trades([option_trade(1, at(2), block_trade_id="B")]).frame.to_dict("records")
    assert row["available_at"] - row["period_end"] == BLOCK_DELAY == 8 * HOUR


def test_a_window_of_no_length_asks_nothing():
    made = venue()
    batch = provider(made).trades("BTC", END, END)
    assert (len(batch.frame), batch.gaps, made.asked) == (0, (), [])
    with pytest.raises(SchemaError):
        provider(made).trades("BTC", END, BEGIN)
    with pytest.raises(SchemaError):
        provider(made).trades("BTC", BEGIN.replace(tzinfo=None), END)


def test_the_window_holds_its_start_and_not_its_end():
    rows = [option_trade(1, millis(BEGIN) - 1), option_trade(2, millis(BEGIN)), option_trade(3, millis(END))]
    made = venue(trades=rows)
    made.fail[WWW_HOST, TRADE_METHOD] = (200, {"result": {"trades": rows, "has_more": False}})
    batch = provider(made).trades("BTC", BEGIN, END)
    assert list(batch.frame.venue_trade_id) == ["T2"]
    assert batch.gaps == ()


def test_a_trade_at_the_end_alone_leaves_the_window_empty():
    made = venue()
    made.fail[WWW_HOST, TRADE_METHOD] = (200, {"result": {"trades": [option_trade(1, millis(END))], "has_more": False}})
    assert provider(made).trades("BTC", BEGIN, END).gaps == (Gap(BEGIN, END, "empty", ANY),)


@pytest.mark.parametrize("included", [True, False])
def test_the_last_millisecond_of_a_window_is_not_lost_whatever_the_venue_means_by_its_end(included):
    made = venue(trades=[option_trade(1, millis(END) - 1), option_trade(2, millis(END))])
    made.end_included = included
    batch = provider(made).trades("BTC", BEGIN, END)
    assert (list(batch.frame.venue_trade_id), batch.gaps) == (["T1"], ())


@pytest.mark.parametrize("included", [True, False])
def test_a_last_page_of_trades_at_the_end_is_the_end(included):
    made = venue(trades=[option_trade(1, at(1)), *[option_trade(n, millis(END)) for n in range(2, 1500)]])
    made.end_included = included
    batch = provider(made).trades("BTC", BEGIN, END)
    assert (list(batch.frame.venue_trade_id), batch.gaps) == (["T1"], ())


def test_a_window_finer_than_a_millisecond():
    made = venue(trades=[option_trade(1, millis(BEGIN)), option_trade(2, millis(BEGIN) + 1)])
    batch = provider(made).trades("BTC", BEGIN + timedelta(microseconds=1), END)
    assert list(batch.frame.venue_trade_id) == ["T2"]


# 2,500 trades; the numbers 995 to 1004 share the millisecond in which page 1 ends.
MANY = [option_trade(n, at(2, min(n, 995) if n < 1005 else n)) for n in range(2500)]


@pytest.mark.parametrize("included", [True, False])
def test_paging_neither_loses_nor_repeats(included):
    made = venue(trades=MANY)
    made.end_included = included
    batch = provider(made).trades("BTC", BEGIN, END)
    assert sorted(batch.frame.venue_trade_id) == sorted(t["trade_id"] for t in MANY)
    assert batch.gaps == ()
    starts = [int(query["start_timestamp"]) for _, _, query in made.asked]
    assert starts == [millis(BEGIN), at(2, 995), MANY[1994]["timestamp"]]
    assert [d.rows for d in batch.downloads] == [1000, 995, 505]


def test_a_page_that_does_not_advance_ends_with_a_gap():
    stamp = at(2)
    made = venue(trades=[option_trade(1, at(3)), *[option_trade(n, stamp) for n in range(2, 1102)]])
    batch = provider(made).trades("BTC", BEGIN, END)
    assert len(made.asked) == 2
    assert len(batch.frame) == 1001  # one more than a page: the second one held one that was new
    assert batch.gaps == (Gap(END - 2 * HOUR, END, "error", ANY),)


def third_page_fails(answer):
    made = venue(trades=MANY)
    count: list[int] = []

    def fail(query):
        count.append(1)
        return answer if len(count) == 3 else None

    made.fail[WWW_HOST, TRADE_METHOD] = fail
    return made


@pytest.mark.parametrize(
    ("answer", "reason"),
    [
        ((500, {}), "error"),
        ((451, {}), "geo"),
        ((429, {}), "rate_limit"),
        ((200, {"error": {"code": 1}}), "error"),
        ((200, {"result": {"trades": []}}), "error"),
        ((200, {"result": {"trades": {}, "has_more": False}}), "error"),
        ((200, {"result": {"trades": [], "has_more": "no"}}), "error"),
        ((200, {"result": {"trades": [], "has_more": True}}), "error"),
        ((200, {"result": []}), "error"),
    ],
)
def test_a_failure_on_page_3_keeps_two_pages_and_reports_the_rest(answer, reason):
    batch = provider(third_page_fails(answer), rate_limit_tries=1).trades("BTC", BEGIN, END)
    assert len(batch.frame) == 1995
    last = END - 2 * HOUR + timedelta(milliseconds=MANY[1994]["timestamp"] - at(2))
    assert batch.gaps == (Gap(last, END, reason, ANY),)


def test_a_failure_on_page_1_is_a_gap_for_the_whole_window():
    made = venue(trades=MANY)
    made.fail[WWW_HOST, TRADE_METHOD] = (500, {})
    batch = provider(made).trades("BTC", BEGIN, END)
    assert len(batch.frame) == 0
    assert batch.gaps == (Gap(BEGIN, END, "error", ANY),)
    assert batch.gaps[0].detail == f"BTC: GET {WWW_HOST}/api/v2/public/{TRADE_METHOD}: status 500"


def test_pages_out_of_order_are_not_trusted():
    made = venue()
    rows = [option_trade(1, at(2, 5)), option_trade(2, at(2, 1))]
    made.fail[WWW_HOST, TRADE_METHOD] = (200, {"result": {"trades": rows, "has_more": True}})
    batch = provider(made).trades("BTC", BEGIN, END)
    assert batch.gaps == (Gap(BEGIN, END, "error", ANY),)
    assert len(made.asked) == 1


def pages(*answers):
    """A main host that answers these pages in turn: (rows, has_more), or a status and a body."""
    made = venue()
    left = list(answers)

    def turn(query):
        rows, more = left.pop(0)
        return (rows, more) if isinstance(rows, int) else (200, {"result": {"trades": rows, "has_more": more}})

    made.fail[WWW_HOST, TRADE_METHOD] = turn
    return made


MS = timedelta(milliseconds=1)
UNREAD = {"price": None}


def test_a_page_out_of_order_is_not_ended_by_a_trade_at_the_end():
    made = pages(([option_trade(n, millis(END) - n) for n in range(1000)], True))
    batch = provider(made).trades("BTC", BEGIN, END)
    assert len(batch.frame) == 999
    assert batch.gaps == (Gap(BEGIN, END, "error", ANY),)


def test_a_trade_at_the_end_in_the_middle_of_a_page_shows_that_it_is_out_of_order():
    made = pages(([option_trade(1, at(2)), option_trade(2, millis(END)), option_trade(3, at(1))], True))
    batch = provider(made).trades("BTC", BEGIN, END)
    assert batch.gaps == (Gap(BEGIN, END, "error", ANY),)


def test_a_last_page_out_of_order_loses_nothing():
    made = pages(([option_trade(1, at(1)), option_trade(2, at(2)), option_trade(3, millis(END))], False))
    batch = provider(made).trades("BTC", BEGIN, END)
    assert (list(batch.frame.venue_trade_id), batch.gaps) == (["T1", "T2"], ())


def test_on_a_page_out_of_order_a_row_without_a_stamp_may_lie_anywhere():
    rows = [option_trade(1, at(1)), option_trade(2) | {"timestamp": None}, option_trade(3, at(2))]
    (gap,) = provider(pages((rows, False))).trades("BTC", BEGIN, END).gaps
    assert (gap.start, gap.end) == (BEGIN, END)


def test_unreadable_trades_far_apart_are_two_gaps():
    good = [option_trade(n, at(10, n)) for n in range(2, 900)]
    rows = [option_trade(1, at(19.5)) | UNREAD, *good, option_trade(900, at(0.5)) | UNREAD]
    batch = trades(rows)
    first, second = (END - 19.5 * HOUR, END - 0.5 * HOUR)
    assert len(batch.frame) == 898
    assert [(gap.start, gap.end) for gap in batch.gaps] == [(first, first + MS), (second, second + MS)]
    assert all("2 rows cannot be read" in gap.detail for gap in batch.gaps)


def test_unreadable_trades_that_touch_are_one_gap():
    rows = [option_trade(1, at(2)) | UNREAD, option_trade(2, at(2, 1)) | UNREAD, option_trade(3, at(2, 1)) | UNREAD]
    (gap,) = trades(rows).gaps
    assert (gap.start, gap.end) == (END - 2 * HOUR, END - 2 * HOUR + 2 * MS)


def test_many_unreadable_trades_are_one_warning(caplog):
    batch = trades([option_trade(n, at(2, 10 * n)) | UNREAD for n in range(40)])
    assert len(batch.gaps) == 40
    (record,) = caplog.records
    assert "40 rows cannot be read" in record.getMessage()


def stampless_end_of_page_1(second):
    first = [option_trade(1, at(3)), option_trade(2, at(2.5)), option_trade(3) | {"timestamp": None}]
    return pages((first, True), second)


def test_a_row_without_a_stamp_that_ends_a_page_is_bounded_by_the_next_page():
    second = ([option_trade(2, at(2.5)), option_trade(4, at(2)), option_trade(5, at(0.5))], False)
    batch = provider(stampless_end_of_page_1(second)).trades("BTC", BEGIN, END)
    (gap,) = batch.gaps
    assert (gap.start, gap.end) == (END - 2.5 * HOUR, END - 2 * HOUR + MS)


def test_a_row_without_a_stamp_before_a_page_that_fails_is_not_stretched_over_the_rest():
    batch = provider(stampless_end_of_page_1((500, {}))).trades("BTC", BEGIN, END)
    last = END - 2.5 * HOUR
    assert [(gap.start, gap.end) for gap in batch.gaps] == [(last, END), (last, last + MS)]


def test_a_row_without_a_stamp_stays_open_when_the_next_page_reads_nothing_later():
    second = ([option_trade(2, at(2.5))], False)
    (gap,) = provider(stampless_end_of_page_1(second)).trades("BTC", BEGIN, END).gaps
    assert (gap.start, gap.end) == (END - 2.5 * HOUR, END)


NAMELESS = {"trade_id": None, "timestamp": None}


def nameless_end_of_page_1(second):
    """Page 1 ends with a trade at 2.5 hours before the end and a row without id and stamp."""
    return pages(([option_trade(1, at(3)), option_trade(2, at(2.5)), option_trade(3) | NAMELESS], True), second)


def test_a_nameless_row_that_the_next_page_repeats_is_the_same_row(caplog):
    second = [option_trade(2, at(2.5)), option_trade(3) | NAMELESS, option_trade(4, at(2.5))]
    batch = provider(nameless_end_of_page_1((second, False))).trades("BTC", BEGIN, END)
    last = END - 2.5 * HOUR
    assert [(gap.start, gap.end) for gap in batch.gaps] == [(last, last + MS)]
    assert "1 rows cannot be read" in caplog.text


def test_a_nameless_row_with_the_last_stamp_is_counted_once(caplog):
    odd = option_trade(3, at(2.5)) | {"trade_id": None}
    first = [option_trade(1, at(3)), option_trade(2, at(2.5)), odd]
    made = pages((first, True), ([option_trade(2, at(2.5)), odd, option_trade(4, at(1))], False))
    (gap,) = provider(made).trades("BTC", BEGIN, END).gaps
    assert (gap.start, gap.end) == (END - 2.5 * HOUR, END - 2.5 * HOUR + MS)
    assert "1 rows cannot be read" in caplog.text


def test_a_nameless_row_that_the_next_page_does_not_repeat_keeps_its_gap():
    (gap,) = provider(nameless_end_of_page_1(([option_trade(2, at(2.5))], False))).trades("BTC", BEGIN, END).gaps
    assert (gap.start, gap.end) == (END - 2.5 * HOUR, END)


def test_of_two_nameless_rows_the_one_that_does_not_come_again_keeps_its_gap():
    first = [option_trade(1, at(2.5)), option_trade(2, at(2.5)) | {"trade_id": None}, option_trade(3) | NAMELESS]
    second = [option_trade(1, at(2.5)), option_trade(2, at(2.5)) | {"trade_id": None}]
    (gap,) = provider(pages((first, True), (second, False))).trades("BTC", BEGIN, END).gaps
    assert (gap.start, gap.end) == (END - 2.5 * HOUR, END)


def test_a_nameless_row_before_a_page_that_fails_keeps_its_gap():
    batch = provider(nameless_end_of_page_1((500, {}))).trades("BTC", BEGIN, END)
    last = END - 2.5 * HOUR
    assert [(gap.start, gap.end) for gap in batch.gaps] == [(last, END), (last, last + MS)]


def test_a_trade_that_is_read_when_it_comes_again_leaves_no_gap(caplog):
    first = [option_trade(1, at(3)), option_trade(2, at(2)) | UNREAD]
    made = pages(([*first, option_trade(3, at(2))], True), ([option_trade(2, at(2)), option_trade(4, at(1))], False))
    batch = provider(made).trades("BTC", BEGIN, END)
    assert sorted(batch.frame.venue_trade_id) == ["T1", "T2", "T3", "T4"]
    assert (batch.gaps, caplog.records) == ((), [])


def test_what_lies_after_the_clock_is_a_gap_and_is_not_asked_for():
    made = venue(trades=[option_trade(1, at(2)), option_trade(2, millis(START) + 1000)])
    batch = provider(made).trades("BTC", BEGIN, START + HOUR)
    assert list(batch.frame.venue_trade_id) == ["T1"]
    assert batch.gaps == (Gap(START, START + HOUR, "empty", "BTC: after the clock"),)
    assert [query["end_timestamp"] for _, _, query in made.asked] == [str(millis(START))]


def test_a_window_wholly_after_the_clock_asks_nothing():
    made = venue()
    batch = provider(made).trades("BTC", START + HOUR, START + 2 * HOUR)
    assert batch.gaps == (Gap(START + HOUR, START + 2 * HOUR, "empty", "BTC: after the clock"),)
    assert made.asked == []


# Our clock is 12 hours fast: the venue has the time NOON, nothing has traded after it, and up to 8 hours before it
# block trades can still come.
NOON = START - 12 * HOUR
SETTLED = NOON - BLOCK_DELAY
AHEAD = "our clock is ahead of that of the venue; later trades can still come"


def ahead(**parts):
    made = venue(trades=[option_trade(n, millis(NOON - n * HOUR)) for n in range(1, 40)], **parts)
    made.clock_error = NOON - START
    return made


@pytest.mark.parametrize("start", [BEGIN, START - timedelta(hours=30)])  # read from the main host and the history
@pytest.mark.parametrize("scope", ["BTC", "ETH"])  # with trades and without
def test_hours_that_have_not_happened_at_the_venue_are_never_done(tmp_path, start, scope):
    made = ahead()
    batch = provider(made).trades(scope, start, START + HOUR)
    assert {host for host, _, _ in made.asked} >= {WWW_HOST if start == BEGIN else HISTORY_HOST}
    assert batch.gaps[-2:] == (
        Gap(SETTLED, START, "empty", f"{scope}: {AHEAD}"),
        Gap(START, START + HOUR, "empty", f"{scope}: after the clock"),
    )
    assert all(gap.end <= SETTLED for gap in batch.gaps[:-2])
    assert (len(batch.frame) > 0) == (scope == "BTC")
    store = Store(tmp_path / "store")
    batch = provider(ahead()).trades(scope, start, START)  # up to our now, as `data fetch` asks
    store_window(store, "deribit", scope, (start, START), batch, settled=START - 8 * HOUR, now=START)
    missing = Coverage(store).missing("option_trades", "deribit", scope, (start, START))
    assert missing == ((SETTLED if scope == "BTC" else start, START),)


def test_a_window_wholly_after_the_time_of_the_venue_is_one_gap():
    batch = provider(ahead()).trades("BTC", NOON + HOUR, START)
    assert batch.gaps == (Gap(NOON + HOUR, START, "empty", f"BTC: {AHEAD}"),)


def test_a_window_that_ends_before_the_time_of_the_venue_is_cut_where_block_trades_can_still_come():
    batch = provider(ahead()).trades("BTC", BEGIN, NOON - HOUR)
    assert batch.gaps == (Gap(SETTLED, NOON - HOUR, "empty", f"BTC: {AHEAD}"),)
    assert batch.frame.period_end.max() == NOON - 2 * HOUR  # what was read is kept
    assert provider(ahead()).trades("BTC", BEGIN, SETTLED).gaps == ()


def test_a_window_that_ends_just_after_the_time_of_the_venue_is_cut_too():
    end = NOON + timedelta(seconds=30)  # less than clock_warn_s after it, and our clock is 12 hours fast
    assert provider(ahead()).trades("BTC", BEGIN, end).gaps == (Gap(SETTLED, end, "empty", ANY),)


def test_a_failure_is_cut_at_the_time_of_the_venue():
    made = ahead()
    made.fail[HISTORY_HOST, TRADE_METHOD] = (500, {})
    batch = provider(made).trades("BTC", START - timedelta(hours=30), START)
    assert [(gap.start, gap.end, gap.reason) for gap in batch.gaps] == [
        (START - timedelta(hours=30), CUT, "error"),
        (SETTLED, START, "empty"),
    ]


def test_a_failure_in_the_hours_that_can_still_change_stays_a_failure(tmp_path):
    made = ahead()
    made.fail[WWW_HOST, TRADE_METHOD] = lambda query: (500, {}) if int(query["start_timestamp"]) > at(20) else None
    made.trades = [option_trade(n, millis(NOON - 3 * HOUR) - n) for n in range(1500)]
    batch = provider(made).trades("BTC", BEGIN, START)
    failed = batch.gaps[0].start
    assert SETTLED < failed < NOON - 3 * HOUR
    around = [(SETTLED, failed, "empty"), (failed, NOON, "error"), (NOON, START, "empty")]
    assert sorted((gap.start, gap.end, gap.reason) for gap in batch.gaps) == around
    store = Store(tmp_path / "store")
    store_window(store, "deribit", "BTC", (BEGIN, START), batch, settled=START, now=START)
    listed = Coverage(store).gaps("option_trades")  # what `data gaps` shows: one reason for each stretch
    assert list(zip(listed.start, listed.end, listed.reason, strict=True)) == around


def fetched(source, store, now):
    return fetch_trades(
        source,
        store,
        scopes=("BTC",),
        start=datetime(2026, 1, 4, tzinfo=UTC),
        end=now,
        now=now,
        settle=BLOCK_DELAY,
        estimate_days=7,
        max_failed_days=1,
        min_free_gb=0,
        confirm=lambda found: found.allowed,
        free_bytes=lambda: 1,
        progress=lambda done, total: None,
    )


def test_a_block_trade_that_was_late_is_found_once_the_clock_is_right(tmp_path):
    store, made = Store(tmp_path / "store"), ahead()
    report = fetched(provider(made), store, START)
    assert report.gaps  # these hours are on record: 12 of them are more than the clock can settle by itself
    assert Coverage(store).last_end("option_trades", "deribit", "BTC") == SETTLED
    late = option_trade(77, millis(SETTLED + HOUR), block_trade_id="b")
    right = venue(trades=[*made.trades, late, *(option_trade(-n, millis(NOON + n * HOUR)) for n in range(1, 9))])
    right.clock.sleep(-3 * 3600)  # nine hours after the first run
    now = right.clock.now()
    assert fetched(provider(right), store, now).gaps == ()
    assert {query["start_timestamp"] for _, _, query in right.asked[:1]} == {str(millis(SETTLED))}
    assert "T77" in set(store.read("trades")["venue_trade_id"])
    assert Coverage(store).last_end("option_trades", "deribit", "BTC") == now - BLOCK_DELAY


# With the second one, the last 8 hours by our clock begin just after midnight, and by that of the venue before it.
@pytest.mark.parametrize("hours", [0, 20 + 1 / 60])
def test_a_clock_two_minutes_fast_is_no_failure_and_leaves_no_gap_to_report(tmp_path, hours):
    made = venue(trades=[option_trade(n, millis(START - n * HOUR / 2)) for n in range(-60, 72)])
    made.clock.sleep(hours * 3600)
    made.clock_error = timedelta(minutes=-2)
    now, store = made.clock.now(), Store(tmp_path / "store")
    made.trades = [trade for trade in made.trades if trade["timestamp"] < millis(now) - 120_000]
    report = fetched(provider(made), store, now)
    assert (report.gaps, report.stopped, report.failed_days) == ((), "", {})
    assert Coverage(store).last_end("option_trades", "deribit", "BTC") == now - timedelta(minutes=2) - BLOCK_DELAY


def test_the_time_of_the_venue_is_that_of_the_last_page():
    def page(rows, more, sent):
        return 200, {"result": {"trades": rows, "has_more": more}, "usOut": millis(sent) * 1000}

    first = page([option_trade(1, at(19))], True, NOON)
    second = page([option_trade(1, at(19)), option_trade(2, millis(NOON + HOUR / 2))], False, NOON + HOUR)
    batch = provider(pages(first, second)).trades("BTC", BEGIN, START)
    assert len(batch.frame) == 2
    assert batch.gaps == (Gap(SETTLED + HOUR, START, "empty", ANY),)


def test_a_clock_that_is_set_right_during_the_call_leaves_no_hour_that_has_not_happened(monkeypatch):
    made = ahead()
    usual = made.answer

    def answer(*asked):
        made.clock.sleep((NOON - START).total_seconds())
        made.clock_error = timedelta(0)
        return usual(*asked)

    monkeypatch.setattr(made, "answer", answer)
    assert provider(made).trades("BTC", BEGIN, START).gaps == (Gap(SETTLED, START, "empty", ANY),)


@pytest.mark.parametrize("seconds", [12 * 3600, 61, 60, 0, -60])
def test_a_venue_that_is_ahead_or_hardly_behind_changes_nothing(seconds):
    made = venue(trades=[option_trade(1, at(2))])
    made.clock_error = timedelta(seconds=seconds)
    assert provider(made).trades("BTC", BEGIN, START).gaps == ()


def with_a_huge_number(body) -> bytes:
    """A body in which the text "HUGE" is an integer of more digits than Python reads."""
    return json.dumps(body).replace('"HUGE"', "9" * 5000).encode()


@pytest.mark.parametrize("name", ["price", "amount", "timestamp"])
def test_a_huge_integer_loses_its_row_only(name):
    made = venue()
    rows = [option_trade(1, at(3)), option_trade(2, at(2)) | {name: "HUGE"}]
    made.fail[WWW_HOST, TRADE_METHOD] = (200, with_a_huge_number({"result": {"trades": rows, "has_more": False}}))
    batch = provider(made).trades("BTC", BEGIN, END)
    assert list(batch.frame.venue_trade_id) == ["T1"]
    (gap,) = batch.gaps
    assert "1 rows cannot be read" in gap.detail


def test_a_huge_integer_in_the_chain_loses_its_row_only():
    made = venue()
    rows = [option_summary(), option_summary("BTC-5JAN27-90000-C", open_interest="HUGE")]
    made.fail[WWW_HOST, CHAIN] = (200, with_a_huge_number({"result": rows, "usOut": "HUGE"}))
    batch = provider(made).settling_in(("coin",)).option_chain("BTC")
    assert len(batch.frame) == 1
    (gap,) = batch.gaps
    assert "1 rows cannot be read" in gap.detail


def test_trade_columns():
    row = trades(
        [option_trade(1, at(2), direction="sell", iv=60.0, amount=0.5, block_trade_id="b", liquidation="M")]
    ).frame.iloc[0]
    assert (row.side, row.iv, row.qty_base, row.raw_unit, row.is_block, row.is_liquidation, row.pit) == (
        "sell",
        0.6,
        0.5,
        "BTC",
        True,
        True,
        "rule",
    )
    assert row.raw_qty == 0.5  # the amount: no contract size is assumed
    assert (row.price, row.mark, row.index_price, row.price_unit) == (0.021, 0.022, 50_200.0, "BTC")
    assert (row.venue_trade_id, row.instrument_id, row.venue, row.source) == (
        "T1",
        "deribit:option:BTC-5JAN27-100000-C",
        "deribit",
        "deribit:rest",
    )
    assert row.period_end == END - 2 * HOUR
    assert row.ts_raw == row.period_end
    assert row.available_at == row.period_end + 8 * HOUR  # a block trade, however early it was read
    assert row.first_seen_at == row.retrieved_at == START


@pytest.mark.parametrize(("extra", "late"), [({}, False), ({"block_rfq_id": 3}, True), ({"combo_id": "c"}, False)])
def test_only_a_block_trade_is_known_late(extra, late):
    row = trades([option_trade(1, at(2), **extra)]).frame.iloc[0]
    assert (row.is_block, row.is_liquidation) == (late, False)
    assert row.available_at == row.period_end + (8 * HOUR if late else timedelta(0))


@pytest.mark.parametrize("empty", [None, 0.0])
def test_a_zero_or_missing_volatility_of_a_trade_is_missing(empty):
    row = trades([option_trade(1, at(2), iv=empty)]).frame.iloc[0]
    assert pd.isna(row.iv)


@pytest.mark.parametrize(
    "broken",
    [
        {"price": None},
        {"price": 0.0},
        {"price": "0.02"},
        {"price": 10**400},
        {"amount": None},
        {"amount": -1.0},
        {"direction": "zero"},
        {"trade_id": None},
        {"trade_id": SURROGATE},
        {"trade_id": 12},
        {"instrument_name": None},
        {"iv": True},
        {"timestamp": None},
        {"timestamp": 10**400},
        {"timestamp": 1.5},
    ],
)
def test_a_trade_that_cannot_be_read_is_a_gap_and_the_others_stay(broken, caplog):
    made = venue()
    rows = [option_trade(1, at(3)), option_trade(2, at(2)) | broken, option_trade(3, at(1))]
    made.fail[WWW_HOST, TRADE_METHOD] = (200, {"result": {"trades": rows, "has_more": False}})
    batch = provider(made).trades("BTC", BEGIN, END)
    assert list(batch.frame.venue_trade_id) == ["T1", "T3"]
    (gap,) = batch.gaps
    assert gap.reason == "error"
    assert "1 rows cannot be read" in gap.detail
    if "timestamp" in broken:  # where it is missing is not known: somewhere on its page
        assert (gap.start, gap.end) == (END - 3 * HOUR, END - HOUR + timedelta(milliseconds=1))
    else:
        assert (gap.start, gap.end) == (END - 2 * HOUR, END - 2 * HOUR + timedelta(milliseconds=1))
    assert len(caplog.records) == 1


@pytest.mark.parametrize(
    ("place", "span"),
    [(0, (BEGIN, END - 3 * HOUR)), (2, (END - HOUR, END))],
    ids=["first", "last"],
)
def test_a_trade_without_a_stamp_may_lie_up_to_its_neighbours(place, span):
    made = venue()
    rows = [option_trade(1, at(3)), option_trade(2, at(1))]
    rows.insert(place, option_trade(3) | {"timestamp": None})
    made.fail[WWW_HOST, TRADE_METHOD] = (200, {"result": {"trades": rows, "has_more": False}})
    (gap,) = provider(made).trades("BTC", BEGIN, END).gaps
    extra = timedelta(milliseconds=1) if place == 0 else timedelta(0)
    assert (gap.start, gap.end) == (span[0], span[1] + extra)


def test_a_row_that_is_no_row_is_a_gap():
    made = venue()
    made.fail[WWW_HOST, TRADE_METHOD] = (200, {"result": {"trades": [None, option_trade(1, at(2))], "has_more": False}})
    batch = provider(made).trades("BTC", BEGIN, END)
    assert len(batch.frame) == 1
    assert len(batch.gaps) == 1


def test_paging_in_the_usdc_half_advances_over_other_coins():
    rows = [option_trade(n, at(3, n), "SOL_USDC-5JAN27-100-C") for n in range(1500)]
    rows.append(option_trade(5000, at(2), "BTC_USDC-5JAN27-100000-C"))
    made = venue(trades=rows)
    batch = provider(made).trades("BTC_USDC", BEGIN, END)
    assert len(made.asked) == 2
    (row,) = batch.frame.to_dict("records")
    assert (row["venue_trade_id"], row["price_unit"], row["raw_unit"]) == ("T5000", "USDC", "BTC")
    assert batch.gaps == ()


def test_trades_of_other_coins_only_are_an_answer(caplog):
    batch = trades([option_trade(1, at(2), "XRP_USDC-5JAN27-0d6-C")], scope="BTC_USDC")
    assert (len(batch.frame), batch.gaps, caplog.records) == (0, (), [])


def test_the_coin_and_usdc_scopes_keep_to_their_own():
    rows = [option_trade(1, at(2)), option_trade(2, at(2), "BTC_USDC-5JAN27-100000-C")]
    made = venue()
    made.fail[WWW_HOST, TRADE_METHOD] = (200, {"result": {"trades": rows, "has_more": False}})
    assert list(provider(made).trades("BTC", BEGIN, END).frame.venue_trade_id) == ["T1"]
    assert list(provider(made).trades("BTC_USDC", BEGIN, END).frame.venue_trade_id) == ["T2"]


@pytest.mark.parametrize(("age", "host"), [(23 * HOUR, WWW_HOST), (24 * HOUR, WWW_HOST), (25 * HOUR, HISTORY_HOST)])
def test_host(age, host):
    made = venue(trades=[option_trade(n, millis(START - HOUR) - 3000 + n) for n in range(1500)])
    batch = provider(made).trades("BTC", START - age, START)
    assert [name for name, _, _ in made.asked] == [host, host]
    assert len(batch.frame) == 1500


OLD_START, CUT = START - timedelta(hours=40), START - timedelta(hours=24)
OLD_AND_NEW = [option_trade(1, millis(CUT - 10 * HOUR)), option_trade(2, millis(CUT + HOUR))]
SWITCHED_OFF = [
    (404, {}),
    (410, {}),
    "unresolved",
    (200, {"error": {"code": 1, "message": "method_switched_off_by_admin"}}),
    (400, {"error": {"code": 1, "message": "method_switched_off_by_admin"}}),
]


@pytest.mark.parametrize("answer", SWITCHED_OFF)
def test_a_switched_off_history_is_retired(answer):
    made = venue(trades=OLD_AND_NEW)
    made.fail[HISTORY_HOST, TRADE_METHOD] = answer
    batch = provider(made).trades("BTC", OLD_START, START)
    assert list(batch.frame.venue_trade_id) == ["T2"]
    assert batch.gaps == (Gap(OLD_START, CUT, "retired", ANY),)
    assert [(host, query["start_timestamp"]) for host, _, query in made.asked] == [
        (HISTORY_HOST, str(millis(OLD_START))),
        (WWW_HOST, str(millis(CUT))),
    ]


@pytest.mark.parametrize("answer", SWITCHED_OFF)
def test_a_switched_off_history_and_a_window_that_is_old_only(answer):
    made = venue(trades=OLD_AND_NEW)
    made.fail[HISTORY_HOST, TRADE_METHOD] = answer
    batch = provider(made).trades("BTC", OLD_START, CUT - HOUR)
    assert len(batch.frame) == 0
    assert batch.gaps == (Gap(OLD_START, CUT - HOUR, "retired", ANY),)
    probed = [(WWW_HOST, INDEX)] if answer == "unresolved" else []  # an unknown host means nothing by itself
    assert [(host, method) for host, method, _ in made.asked] == [(HISTORY_HOST, TRADE_METHOD), *probed]


@pytest.mark.parametrize("end", [START, CUT - HOUR])
def test_no_network_at_all_is_not_a_retired_host(end):
    made = venue(trades=OLD_AND_NEW)
    for host, method in ((HISTORY_HOST, TRADE_METHOD), (WWW_HOST, TRADE_METHOD), (WWW_HOST, INDEX)):
        made.fail[host, method] = "unresolved"
    batch = provider(made).trades("BTC", OLD_START, end)
    assert len(batch.frame) == 0
    assert batch.gaps == (Gap(OLD_START, end, "error", ANY),)


NOT_RETIRED = [(500, {}), (200, {"error": {"code": 1, "message": "too_busy"}}), (200, {"result": []})]


@pytest.mark.parametrize(("answer", "reason"), [((451, {}), "geo"), ((429, {}), "rate_limit")])
def test_after_a_refusal_of_the_history_nobody_else_is_asked(answer, reason):
    made = venue(trades=OLD_AND_NEW)
    made.fail[HISTORY_HOST, TRADE_METHOD] = answer
    batch = provider(made, rate_limit_tries=1).trades("BTC", OLD_START, START)
    assert batch.gaps == (Gap(OLD_START, START, reason, ANY),)
    assert {host for host, _, _ in made.asked} == {HISTORY_HOST}


@pytest.mark.parametrize("answer", NOT_RETIRED)
def test_a_history_that_fails_does_not_cost_the_last_day(answer):
    made = venue(trades=OLD_AND_NEW)
    made.fail[HISTORY_HOST, TRADE_METHOD] = answer
    batch = provider(made).trades("BTC", OLD_START, START)
    assert list(batch.frame.venue_trade_id) == ["T2"]
    assert batch.gaps == (Gap(OLD_START, CUT, "error", ANY),)
    assert [(host, query["start_timestamp"]) for host, _, query in made.asked] == [
        (HISTORY_HOST, str(millis(OLD_START))),
        (WWW_HOST, str(millis(CUT))),
    ]


@pytest.mark.parametrize("answer", NOT_RETIRED)
def test_a_history_that_fails_and_a_window_that_is_old_only(answer):
    made = venue(trades=OLD_AND_NEW)
    made.fail[HISTORY_HOST, TRADE_METHOD] = answer
    batch = provider(made).trades("BTC", OLD_START, CUT - HOUR)
    assert batch.gaps == (Gap(OLD_START, CUT - HOUR, "error", ANY),)
    assert [host for host, _, _ in made.asked] == [HISTORY_HOST]


NOTHING = (200, {"result": {"trades": [], "has_more": False}})


def test_a_history_without_a_trade_does_not_cost_the_last_day():
    made = venue(trades=[option_trade(1, millis(START - HOUR), "BTC_USDC-5JAN27-100000-C")])
    made.fail[HISTORY_HOST, TRADE_METHOD] = NOTHING
    batch = provider(made).trades("BTC_USDC", OLD_START, START)
    assert list(batch.frame.venue_trade_id) == ["T1"]
    assert batch.gaps == (Gap(OLD_START, CUT, "empty", ANY),)


def test_neither_host_has_a_trade():
    made = venue()
    batch = provider(made).trades("BTC", OLD_START, START)
    assert batch.gaps == (Gap(OLD_START, CUT, "empty", ANY), Gap(CUT, START, "empty", ANY))


def test_a_history_that_fails_in_the_middle_keeps_what_it_gave():
    rows = [option_trade(n, millis(CUT - 10 * HOUR) + n) for n in range(1500)]
    made = venue(trades=[*rows, option_trade(9000, millis(CUT + HOUR))])
    count: list[int] = []

    def second(query):
        count.append(1)
        return (500, {}) if len(count) == 2 else None

    made.fail[HISTORY_HOST, TRADE_METHOD] = second
    batch = provider(made).trades("BTC", OLD_START, START)
    assert len(batch.frame) == 1001
    assert batch.gaps == (Gap(CUT - 10 * HOUR + timedelta(milliseconds=999), CUT, "error", ANY),)


def test_both_hosts_fail():
    made = venue()
    made.fail[HISTORY_HOST, TRADE_METHOD] = (500, {})
    made.fail[WWW_HOST, TRADE_METHOD] = (451, {})
    batch = provider(made).trades("BTC", OLD_START, START)
    assert batch.gaps == (Gap(OLD_START, CUT, "error", ANY), Gap(CUT, START, "geo", ANY))


def test_the_gaps_of_two_hosts_that_fail_meet_also_when_the_clock_has_microseconds():
    made = venue()
    made.clock.time += timedelta(microseconds=300)
    for host in BOTH:
        made.fail[host, TRADE_METHOD] = (500, {})
    end = START + timedelta(microseconds=300)
    first, second = provider(made).trades("BTC", end - 40 * HOUR, end).gaps
    assert (first.start, second.end) == (end - 40 * HOUR, end)
    assert first.end == second.start == CUT + MS


NO_ROWS = [[None], [option_trade(1) | {"timestamp": None}], [option_trade(1, millis(START) + 5000)]]


@pytest.mark.parametrize("rows", NO_ROWS)
def test_a_history_that_gives_no_readable_stamp_does_not_cost_the_last_day(rows):
    made = venue(trades=OLD_AND_NEW)
    made.fail[HISTORY_HOST, TRADE_METHOD] = (200, {"result": {"trades": rows, "has_more": False}})
    batch = provider(made).trades("BTC", OLD_START, START)
    assert list(batch.frame.venue_trade_id) == ["T2"]
    assert batch.gaps == (Gap(OLD_START, CUT, "error", ANY),)


@pytest.mark.parametrize("rows", NO_ROWS)
def test_a_window_with_unreadable_rows_only_is_not_called_empty(rows):
    made = venue()
    for host in BOTH:
        made.fail[host, TRADE_METHOD] = (200, {"result": {"trades": rows, "has_more": False}})
    for start, end in ((BEGIN, END), (OLD_START, CUT - HOUR)):
        assert provider(made).trades("BTC", start, end).gaps == (Gap(start, end, "error", ANY),)
    # A row with an id that the main host gives again is one of the last day.
    gaps = sorted(provider(made).trades("BTC", OLD_START, START).gaps, key=lambda gap: gap.start)
    assert (gaps[0].start, gaps[-1].end, gaps[-1].reason) == (OLD_START, START, "error")
    assert len(gaps) == 1 or gaps[0].end == gaps[1].start == CUT


def test_a_history_with_unreadable_rows_only_and_a_quiet_last_day():
    made = venue()
    made.fail[HISTORY_HOST, TRADE_METHOD] = (200, {"result": {"trades": [None], "has_more": False}})
    batch = provider(made).trades("BTC", OLD_START, START)
    assert batch.gaps == (Gap(CUT, START, "empty", ANY), Gap(OLD_START, CUT, "error", ANY))


def test_a_404_of_the_main_host_is_no_retired_history():
    made = venue()
    made.fail[WWW_HOST, TRADE_METHOD] = (404, {})
    assert provider(made).trades("BTC", BEGIN, END).gaps == (Gap(BEGIN, END, "error", ANY),)


def test_a_history_retired_in_the_middle_keeps_what_it_gave():
    rows = [option_trade(n, millis(CUT - 10 * HOUR) + n) for n in range(1500)]
    made = venue(trades=[*rows, option_trade(9000, millis(CUT + HOUR))])
    count: list[int] = []

    def second(query):
        count.append(1)
        return (410, {}) if len(count) == 2 else None

    made.fail[HISTORY_HOST, TRADE_METHOD] = second
    batch = provider(made).trades("BTC", OLD_START, START)
    assert len(batch.frame) == 1001
    assert batch.gaps == (Gap(CUT - 10 * HOUR + timedelta(milliseconds=999), CUT, "retired", ANY),)


def test_a_retired_history_and_a_failing_main_host_are_two_gaps():
    made = venue()
    made.fail[HISTORY_HOST, TRADE_METHOD] = (404, {})
    made.fail[WWW_HOST, TRADE_METHOD] = (500, {})
    batch = provider(made).trades("BTC", OLD_START, START)
    assert batch.gaps == (Gap(OLD_START, CUT, "retired", ANY), Gap(CUT, START, "error", ANY))


def test_a_history_retired_after_it_gave_the_old_part_leaves_no_gap():
    made = venue(trades=[option_trade(n, millis(CUT + HOUR) + n) for n in range(1500)])
    count: list[int] = []

    def second(query):
        count.append(1)
        return (410, {}) if len(count) == 2 else None

    made.fail[HISTORY_HOST, TRADE_METHOD] = second
    batch = provider(made).trades("BTC", OLD_START, START)
    assert (len(batch.frame), batch.gaps) == (1500, ())


def test_the_probe_of_the_main_host_is_recorded():
    made = venue()
    made.fail[HISTORY_HOST, TRADE_METHOD] = "unresolved"
    batch = provider(made).trades("BTC", OLD_START, CUT - HOUR)
    assert [(d.url.rsplit("/", 1)[1], d.rows) for d in batch.downloads] == [(INDEX, 0)]


def test_a_window_before_the_history_is_empty():
    batch = trades([], start=START - timedelta(days=900), end=START - timedelta(days=899))
    assert len(batch.frame) == 0
    assert batch.gaps == (Gap(START - timedelta(days=900), START - timedelta(days=899), "empty", ANY),)


@pytest.mark.parametrize("scope", ["BTC", "BTC_USDC"])
def test_a_window_without_a_trade_is_a_gap(scope):
    assert trades([], scope=scope).gaps == (Gap(BEGIN, END, "empty", ANY),)


def test_nothing_is_requested_before_the_terms_are_accepted(blocked_requests):
    for table in ({"enabled": True, "accept_terms": ""}, {"enabled": False, "accept_terms": "2026-12-01"}):
        with pytest.raises(ProviderDisabledError):
            build("deribit", settings_with(table))
    assert blocked_requests == []


def settings_with(table) -> Settings:
    values: dict[str, Mapping[str, object]] = {"http": MappingProxyType(asdict(SHIPPED))}
    values["providers"] = MappingProxyType({"deribit": MappingProxyType(table)})
    return Settings(Path("config.toml"), MappingProxyType(values), Env({}, {}), "")


def test_the_shipped_profile_keeps_it_off():
    assert tomllib.loads(profile_text())["providers"]["deribit"] == {"enabled": False, "accept_terms": ""}


def test_the_licences():
    rest = DeribitProvider.licences["rest"]
    assert (rest.storage, rest.automated, rest.retention) == ("local", True, "unknown")
    assert not any(
        (rest.redistribute, rest.publish_charts, rest.allow_ml, rest.allow_index, rest.commercial, rest.share_models)
    )
    assert rest.terms_url.startswith("https://support.deribit.com/")


def test_the_contract_suite_passes():
    made = venue(trades=[option_trade(n, millis(START - n * HOUR / 2)) for n in range(1, 49)])
    made.trades[1]["block_trade_id"] = "b"  # an hour old, and known in seven
    source = provider(made)
    assert isinstance(source, OptionChainSource)
    assert isinstance(source, TradeSource)
    probe = Probe(START - timedelta(days=1), START, "1h", None, "BTC", None, None)
    checks = data_checks(source, probe, now=datetime(2026, 12, 25, tzinfo=UTC))
    assert {check.name.split(".")[0] for check in checks} == {"option_quotes", "trades", "source"}
    assert [result for result in run_checks(checks) if not result.passed] == []


def test_the_registry_builds_it_with_a_client_for_each_host(project, monkeypatch):
    seen, clients = [], []

    def http(clock, limits, **options):
        seen.append(options)
        clients.append(Http(clock, limits, **options))
        return clients[-1]

    monkeypatch.setattr(registry, "Http", http)
    edit(project, 'enabled = false\naccept_terms = ""', 'enabled = true\naccept_terms = "2026-12-01"')
    made = build("deribit", load_settings(project / "config.toml"))
    assert isinstance(made, DeribitProvider)
    assert [made._http, made._history] == clients
    assert seen == [{"venue_per_second": 20, "terms_version": "2026-12-01"}] * 2
    entry = registry.providers()["deribit"]
    assert (entry.needs_terms, entry.tables, entry.network) == (True, ("option_quotes", "trades"), True)
    probe = entry.probe(made)
    assert probe.asset_id == "BTC"
    assert timedelta(0) < probe.end - probe.start < timedelta(hours=24)


@pytest.mark.parametrize("asked", [2, 10, 20])
def test_the_pace_of_the_file_is_the_pace(project, asked):
    edit(project, 'enabled = false\naccept_terms = ""', 'enabled = true\naccept_terms = "2026-12-01"')
    edit(project, "requests_per_second = 5", f"requests_per_second = {asked}")
    made = build("deribit", load_settings(project / "config.toml"))
    assert isinstance(made, DeribitProvider)
    assert [client._interval for client in (made._http, made._history)] == [pytest.approx(1 / asked)] * 2


SECRET_URL = "BTC-https://name:word@example.invalid/page?key=hidden"


@pytest.mark.parametrize(
    "row",
    [option_summary(SECRET_URL), option_summary(SECRET_URL.replace("BTC-", "BTC_USDC-"), bid_price="x")],
    ids=["unknown", "other half"],
)
def test_a_name_that_is_shown_is_cleaned(row, caplog):
    chain([row, option_summary()])
    assert "example.invalid/page" in caplog.text
    assert "word" not in caplog.text
    assert "hidden" not in caplog.text


def test_a_trade_id_that_is_shown_is_cleaned(caplog):
    batch = trades([option_trade(1, at(2), trade_id=SECRET_URL, price=None)])
    (gap,) = batch.gaps
    for said in (gap.detail, caplog.text):
        assert "example.invalid/page" in said
        assert "word" not in said
        assert "hidden" not in said


def test_the_refusal_of_a_name_is_cleaned():
    with pytest.raises(SchemaError) as refused:
        parse_option(SECRET_URL)
    assert "example.invalid/page" in str(refused.value)
    assert "hidden" not in str(refused.value)
