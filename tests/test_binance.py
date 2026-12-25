"""The Binance provider on invented answers. Nothing is sent."""

from __future__ import annotations

import logging
import tomllib
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pandas as pd
import pytest

from crypto_quant.config.loader import load_settings, profile_text
from crypto_quant.instruments import FundingSchedule, Specs, Tick, changes, standard_fees
from crypto_quant.models import conform
from crypto_quant.providers import registry
from crypto_quant.providers._http import Http
from crypto_quant.providers.base import Probe
from crypto_quant.providers.binance import BinanceProvider
from crypto_quant.testing.data import data_checks, run_checks
from tests.config_samples import SHIPPED
from tests.payloads import (
    EXPIRY,
    FUNDING_PATH,
    FUTURES_HOST,
    FUTURES_PATH,
    LISTED,
    SPOT_HOST,
    SPOT_PATH,
    START,
    STATE_PATH,
    Clock,
    answers,
    funding_row,
    futures_symbol,
    session,
    spot_symbol,
)

LISTING = datetime(1970, 1, 1, tzinfo=UTC) + timedelta(milliseconds=LISTED)


def provider(scripted: dict, clock: Clock | None = None, asked: list[str] | None = None) -> BinanceProvider:
    clock = clock or Clock()
    asked = [] if asked is None else asked
    unpaced = replace(SHIPPED, requests_per_second=1e9)  # or the pace would move the clock between two requests
    spot, futures = (
        Http(
            clock,
            unpaced,
            session=session(scripted, host, asked),
            sleep=clock.sleep,
            timer=lambda: clock.passed,
            terms_version="v",
        )
        for host in (SPOT_HOST, FUTURES_HOST)
    )
    return BinanceProvider(spot, futures)


def instruments(**parts):
    return provider(answers(**parts)).instruments()


def specs(batch):
    """The specifications of a snapshot, by id."""
    rows = batch.frame
    read = Specs(rows)
    return {name: read.at(name, START).spec for name in rows["instrument_id"]}


def one(batch, name):
    return specs(batch)[name]


def basis(batch, name):
    return batch.frame.set_index("instrument_id").loc[name, "valid_from_basis"]


def test_a_spot_pair():
    batch = instruments()
    spec = one(batch, "binance:spot:AAAUSDT")
    assert spec.price_rule == Tick(Decimal("0.01"))
    assert (spec.calendar, spec.asset_id, spec.quote, spec.settle) == ("24x7", "AAA", "USDT", "USDT")
    assert (spec.qty_step, spec.min_qty, spec.multiplier) == (Decimal("0.001"), Decimal("0.002"), 1)
    assert spec.qty_unit == "base"
    assert (spec.valid_from, spec.valid_to, spec.expiry, spec.funding_schedule) == (START, None, None, None)
    assert spec.fee_schedule == standard_fees("binance", "spot")
    assert spec.maintenance_tiers == ()
    assert basis(batch, "binance:spot:AAAUSDT") == "first_seen"
    assert set(batch.frame["source"]) == {"binance:rest"}
    assert batch.gaps == ()


def test_a_perpetual_starts_when_the_venue_listed_it_and_does_not_expire():
    batch = instruments()
    spec = one(batch, "binance:perp:BBBUSDT")
    assert (spec.kind, spec.valid_from, spec.valid_to, spec.expiry) == ("perp", LISTING, None, None)
    assert (spec.quote, spec.settle, spec.qty_unit) == ("USDT", "BNFCR", "base")
    assert (spec.qty_step, spec.min_qty) == (Decimal("0.1"), Decimal("0.3"))
    assert basis(batch, "binance:perp:BBBUSDT") == "venue"
    assert spec.fee_schedule == standard_fees("binance", "perp")


def test_a_perpetual_on_a_traditional_asset_is_a_perpetual():
    batch = instruments(futures=[futures_symbol(contract="TRADIFI_PERPETUAL", underlying="EQUITY")])
    spec = one(batch, "binance:perp:BBBUSDT")
    assert (spec.kind, spec.asset_class) == ("perp", "tradfi")
    assert spec.funding_schedule == FundingSchedule(4, Decimal("0.02"), Decimal("-0.02"), None, "mark")


@pytest.mark.parametrize("contract", ["CURRENT_QUARTER", "NEXT_QUARTER"])
def test_a_quarterly_future_expires_at_its_delivery(contract):
    batch = instruments(futures=[futures_symbol("BBBUSDT_300329", contract=contract, delivery=EXPIRY)])
    spec = one(batch, "binance:future:BBBUSDT_300329")
    assert spec.expiry == datetime(1970, 1, 1, tzinfo=UTC) + timedelta(milliseconds=EXPIRY)
    assert (spec.valid_to, spec.funding_schedule) == (None, None)


@pytest.mark.parametrize("status", ["SETTLING", "CLOSE"])
def test_an_ended_perpetual_has_an_end(status, caplog):
    ended = START - timedelta(days=1)
    delivery = (ended - datetime(1970, 1, 1, tzinfo=UTC)) // timedelta(milliseconds=1)
    batch = instruments(futures=[futures_symbol(status=status, delivery=delivery)], funding=[funding_row("CCCUSDT")])
    row = batch.frame.set_index("instrument_id").loc["binance:perp:BBBUSDT"]
    assert row["valid_to"] == ended
    assert caplog.records == []  # no word about its funding


@pytest.mark.parametrize(
    "symbols",
    [
        {"spot": [spot_symbol(), spot_symbol("CCCUSDT", "CCC", status="BREAK")]},
        {"spot": [spot_symbol(), spot_symbol("CCCUSDT", "CCC", status="PENDING_TRADING", tick="not read")]},
        {"futures": [futures_symbol(), futures_symbol("CCCUSDT", status="PENDING_TRADING", contract="NEW_KIND")]},
    ],
    ids=["break", "spot pending", "futures pending"],
)
def test_what_does_not_trade_yet_is_left_out_without_a_word(symbols, caplog):
    batch = instruments(**symbols)
    assert not any("CCCUSDT" in name for name in batch.frame["instrument_id"])
    assert (len(batch.frame), batch.gaps, caplog.records) == (2, (), [])


@pytest.mark.parametrize(
    ("underlying", "base", "asset_class"),
    [
        ("COIN", "BBB", "crypto"),
        ("COIN", "USDC", "stable"),
        ("COIN", "WBTC", "wrapped"),
        *[(name, "BBB", "tradfi") for name in ("EQUITY", "HK_EQUITY", "KR_EQUITY", "TW_EQUITY", "CN_EQUITY")],
        ("COMMODITY", "BBB", "tradfi"),
        ("FX", "BBB", "tradfi"),
        ("INDEX", "BBB", "index"),
        ("PREMARKET", "BBB", "premarket"),
    ],
)
def test_the_class_of_a_futures_symbol(underlying, base, asset_class):
    batch = instruments(futures=[futures_symbol(base=base, underlying=underlying)])
    assert one(batch, "binance:perp:BBBUSDT").asset_class == asset_class


@pytest.mark.parametrize(
    "parts",
    [
        {"futures": [futures_symbol(), futures_symbol("CCCUSDT", underlying="NEW_TYPE")]},
        {"futures": [futures_symbol(), futures_symbol("CCCUSDT", contract="NEW_TYPE")]},
        {"futures": [futures_symbol(), futures_symbol("CCCUSDT", status="NEW_TYPE")]},
        {"spot": [spot_symbol(), spot_symbol("CCCUSDT", "CCC", status="NEW_TYPE")]},
    ],
    ids=["underlying", "contract", "futures status", "spot status"],
)
def test_a_type_nobody_knows_leaves_out_its_symbol_only(parts, caplog):
    batch = instruments(**parts)
    assert len(batch.frame) == 2
    assert batch.gaps == ()
    (record,) = caplog.records
    assert (record.levelno, "CCCUSDT" in record.getMessage(), "NEW_TYPE" in record.getMessage()) == (
        logging.WARNING,
        True,
        True,
    )


def test_a_long_list_of_symbols_is_cut_with_its_count(caplog):
    unknown = [futures_symbol(f"C{n}USDT", underlying="NEW_TYPE") for n in range(25)]
    instruments(futures=[futures_symbol(), *unknown])
    assert "and 15 more" in caplog.text
    assert "C24USDT" not in caplog.text


def test_the_funding_schedule_of_a_perpetual():
    spec = one(instruments(), "binance:perp:BBBUSDT")
    assert spec.funding_schedule == FundingSchedule(4, Decimal("0.02"), Decimal("-0.02"), None, "mark")


@pytest.mark.parametrize("status", ["TRADING", "PRE_SETTLE", "SETTLING"])
def test_a_perpetual_without_a_funding_row_that_has_not_ended_is_left_out(status, caplog):
    batch = instruments(futures=[futures_symbol(status=status)], funding=[funding_row("CCCUSDT")])
    assert list(batch.frame["instrument_id"]) == ["binance:spot:AAAUSDT"]
    assert batch.gaps == ()
    assert "BBBUSDT" in caplog.text


@pytest.mark.parametrize("status", ["TRADING", "PRE_SETTLE"])
def test_a_delivered_perpetual_without_a_funding_row_has_ended(status):
    delivery = START - timedelta(days=1)
    millis = (delivery - datetime(1970, 1, 1, tzinfo=UTC)) // timedelta(milliseconds=1)
    batch = instruments(futures=[futures_symbol(status=status, delivery=millis)], funding=[funding_row("CCCUSDT")])
    row = batch.frame.set_index("instrument_id").loc["binance:perp:BBBUSDT"]
    assert (row["valid_to"], batch.gaps) == (delivery, ())


def test_the_perpetuals_without_a_funding_row_give_one_warning(caplog):
    many = [futures_symbol(f"C{n}USDT") for n in range(300)]
    instruments(futures=many, funding=[funding_row("CCCUSDT")])
    (record,) = caplog.records
    assert "and 290 more" in record.getMessage()


def test_a_row_that_is_missing_once_adds_no_version():
    clock = Clock()
    first = provider(answers(), clock).instruments()
    clock.sleep(86400)
    missing = provider(answers(funding=[funding_row("CCCUSDT")]), clock).instruments()
    assert len(changes(first.frame, missing.frame)) == 0
    clock.sleep(86400)
    assert len(changes(first.frame, provider(answers(), clock).instruments().frame)) == 0


def test_a_perpetual_that_settles_closes_with_its_schedule_once_delivered():
    clock = Clock()
    stored = provider(answers(), clock).instruments().frame
    delivery = START + timedelta(days=2)
    millis = (delivery - datetime(1970, 1, 1, tzinfo=UTC)) // timedelta(milliseconds=1)
    settling = answers(futures=[futures_symbol(status="SETTLING", delivery=millis)], funding=[funding_row("CCCUSDT")])
    clock.sleep(86400)
    assert len(changes(stored, provider(settling, clock).instruments().frame)) == 0
    clock.sleep(2 * 86400)
    closing = changes(stored, provider(settling, clock).instruments().frame)
    assert list(closing["instrument_id"]) == ["binance:perp:BBBUSDT"]
    assert list(closing["valid_to"]) == [delivery]
    assert list(closing["funding_schedule"]) == list(
        stored.set_index("instrument_id").loc[["binance:perp:BBBUSDT"], "funding_schedule"]
    )
    clock.sleep(86400)
    stored = pd.concat([stored, closing])
    assert len(changes(stored, provider(settling, clock).instruments().frame)) == 0


@pytest.mark.parametrize(
    "payload", [[{}], [None], [1], [{"symbol": ""}]], ids=["empty row", "null", "number", "no name"]
)
def test_funding_information_without_a_usable_row_leaves_the_perpetuals_out(payload):
    delivery = (START - timedelta(days=1) - datetime(1970, 1, 1, tzinfo=UTC)) // timedelta(milliseconds=1)
    ended = futures_symbol("CCCUSDT", status="SETTLING", delivery=delivery)  # nothing says that it has no schedule
    batch = instruments(futures=[futures_symbol(), ended], funding=payload)
    assert list(batch.frame["instrument_id"]) == ["binance:spot:AAAUSDT"]
    (gap,) = batch.gaps
    assert "fundingInfo" in gap.detail


def test_a_funding_row_of_no_symbol_is_a_gap_and_the_others_are_read(caplog):
    batch = instruments(funding=[funding_row(), {"fundingIntervalHours": 8}])
    assert one(batch, "binance:perp:BBBUSDT").funding_schedule == FundingSchedule(
        4, Decimal("0.02"), Decimal("-0.02"), None, "mark"
    )
    (gap,) = batch.gaps
    assert "fundingInfo" in gap.detail
    assert "fundingInfo" in caplog.text


def test_an_interval_of_no_hours_cannot_be_read():
    batch = instruments(funding=[funding_row(hours=0)])
    assert list(batch.frame["instrument_id"]) == ["binance:spot:AAAUSDT"]
    assert len(batch.gaps) == 1


SURROGATE = "\ud800"


@pytest.mark.parametrize(
    "answer",
    [(200, {"status": 0, "msg": SURROGATE}), (451, {"msg": SURROGATE})],
    ids=["status", "gap"],
)
def test_text_that_utf8_cannot_hold_is_replaced(answer):
    batch = provider(answers() | {STATE_PATH: answer}).status()
    said = [gap.detail for gap in batch.gaps] + list(batch.frame["detail"])
    assert len(said) == 1
    assert "?" in said[0]
    said[0].encode("utf-8")


@pytest.mark.parametrize(
    "number", ["1E+999999999999999", "1E+99999999", "1E-99999999", "0E-99999999", "0.01" + "0" * 50]
)
def test_a_number_of_no_size_leaves_out_its_symbol_only(number):
    batch = instruments(spot=[spot_symbol(), spot_symbol("CCCUSDT", "CCC", tick=number)])
    assert sorted(batch.frame["instrument_id"]) == ["binance:perp:BBBUSDT", "binance:spot:AAAUSDT"]
    (gap,) = batch.gaps
    assert "CCCUSDT" in gap.detail


SECRET_URL = "see https://name:word@example.invalid/page?key=hidden"


def assert_cleaned(said):
    assert "example.invalid/page" in said
    assert "word" not in said
    assert "hidden" not in said


@pytest.mark.parametrize(
    "answer", [(200, {"status": 0, "msg": SECRET_URL}), (451, {"msg": SECRET_URL})], ids=["status", "gap"]
)
def test_a_message_of_the_venue_is_cleaned(answer):
    batch = provider(answers() | {STATE_PATH: answer}).status()
    (said,) = [gap.detail for gap in batch.gaps] + list(batch.frame["detail"])
    assert_cleaned(said)


def test_an_unknown_type_is_cleaned(caplog):
    instruments(futures=[futures_symbol(underlying=SECRET_URL)])
    assert_cleaned(caplog.text)


@pytest.mark.parametrize(
    ("status", "ended"),
    [
        ("TRADING", False),
        ("PRE_DELIVERING", False),
        ("PRE_SETTLE", False),
        ("DELIVERING", True),
        ("DELIVERED", True),
        ("SETTLING", True),
        ("CLOSE", True),
    ],
)
def test_the_states_of_a_contract(status, ended):
    batch = instruments(
        futures=[futures_symbol("BBBUSDT_300329", contract="NEXT_QUARTER", status=status, delivery=EXPIRY)]
    )
    spec = one(batch, "binance:future:BBBUSDT_300329")
    assert (spec.valid_to == spec.expiry, spec.valid_to is None) == (ended, not ended)


def test_a_delivered_future_has_ended():
    delivery = (START - timedelta(days=1) - datetime(1970, 1, 1, tzinfo=UTC)) // timedelta(milliseconds=1)
    batch = instruments(futures=[futures_symbol("BBBUSDT_260104", contract="CURRENT_QUARTER", delivery=delivery)])
    assert batch.frame.set_index("instrument_id").loc["binance:future:BBBUSDT_260104", "valid_to"] == START - timedelta(
        days=1
    )


def test_the_hosts_and_the_order_of_the_requests():
    asked = []
    made = provider(answers(), asked=asked)
    assert (made.instruments().gaps, made.status().gaps) == ((), ())
    assert asked == [SPOT_PATH, FUTURES_PATH, FUNDING_PATH, STATE_PATH]


@pytest.mark.parametrize("funding", [(500, {}), (200, []), (200, {"not": "a list"})], ids=["500", "empty", "shape"])
def test_without_the_funding_information_the_perpetuals_are_left_out(funding):
    future = futures_symbol("BBBUSDT_300329", contract="NEXT_QUARTER", delivery=EXPIRY)
    scripted = answers(futures=[futures_symbol(), future]) | {FUNDING_PATH: funding}
    batch = provider(scripted).instruments()
    assert sorted(batch.frame["instrument_id"]) == ["binance:future:BBBUSDT_300329", "binance:spot:AAAUSDT"]
    (gap,) = batch.gaps
    assert "fundingInfo" in gap.detail


def test_a_funding_row_that_cannot_be_read_leaves_its_perpetual_out(caplog):
    batch = instruments(funding=[funding_row() | {"adjustedFundingRateCap": "much"}])
    assert list(batch.frame["instrument_id"]) == ["binance:spot:AAAUSDT"]
    assert len(batch.gaps) == 1
    assert "BBBUSDT" in caplog.text


def test_the_smallest_order():
    found = specs(instruments())
    assert found["binance:spot:AAAUSDT"].min_notional == 7
    assert found["binance:perp:BBBUSDT"].min_notional == 6


@pytest.mark.parametrize(
    "broken",
    [
        spot_symbol("CCCUSDT", "CCC", tick="0.00000000"),
        spot_symbol("CCCUSDT", "CCC", tick="NaN"),
        spot_symbol("CCCUSDT", "CCC") | {"filters": []},
        spot_symbol("CCCUSDT", "CCC") | {"baseAsset": None},
    ],
    ids=["no tick", "not a number", "no filters", "no base"],
)
def test_a_symbol_that_cannot_be_read_is_a_gap_and_never_a_zero(broken, caplog):
    batch = instruments(spot=[spot_symbol(), broken])
    assert sorted(batch.frame["instrument_id"]) == ["binance:perp:BBBUSDT", "binance:spot:AAAUSDT"]
    (gap,) = batch.gaps
    assert (gap.reason, "CCCUSDT" in gap.detail) == ("error", True)
    assert "CCCUSDT" in caplog.text


def test_a_symbol_with_letters_outside_ascii():
    batch = instruments(spot=[spot_symbol("\u5e01\u5b89USDT", "\u5e01\u5b89")])
    assert "binance:spot:\u5e01\u5b89USDT" in set(batch.frame["instrument_id"])


def test_a_symbol_that_no_id_can_hold_is_left_out(caplog):
    batch = instruments(spot=[spot_symbol(), spot_symbol("CC C:USDT\n", "CCC")])
    assert len(batch.frame) == 2
    assert "CC C:USDT\\n" in caplog.text


def test_a_symbol_that_was_used_again():
    batch = instruments(spot=[spot_symbol("LUNAUSDT", "LUNA")])
    assert "binance:spot:LUNAUSDT#2" in set(batch.frame["instrument_id"])


@pytest.mark.parametrize(("path", "kept"), [("spot", "binance:perp:BBBUSDT"), ("futures", "binance:spot:AAAUSDT")])
@pytest.mark.parametrize(
    ("answer", "reason"),
    [
        ((451, {"code": 0, "msg": "Service unavailable from here"}), "geo"),
        ((200, {"symbols": []}), "empty"),
        ((200, []), "error"),
    ],
    ids=["refused", "empty", "shape"],
)
def test_a_list_that_fails_is_a_gap_and_the_other_is_kept(path, kept, answer, reason):
    scripted = answers()
    scripted[SPOT_PATH if path == "spot" else FUTURES_PATH] = answer
    batch = provider(scripted).instruments()
    assert list(batch.frame["instrument_id"]) == [kept]
    (gap,) = batch.gaps
    assert (gap.reason, gap.start, gap.end) == (reason, START, START)
    if reason == "geo":
        assert "Service unavailable from here" in gap.detail


def test_nothing_at_all_is_an_empty_table_with_gaps():
    batch = instruments(spot=[], futures=[])
    assert len(batch.frame) == 0
    conform("instruments", batch.frame)
    assert len(batch.gaps) == 2


def test_the_downloads():
    batch = instruments()
    assert sorted((d.url.rsplit("/", 1)[1], d.rows, d.terms_version) for d in batch.downloads) == [
        ("exchangeInfo", 1, "v"),
        ("exchangeInfo", 1, "v"),
        ("fundingInfo", 1, "v"),
    ]


def test_the_same_numbers_on_the_next_day_change_nothing():
    clock = Clock()
    first = provider(answers(), clock).instruments()
    clock.sleep(86400)
    again = answers(
        spot=[spot_symbol(tick="0.01")],
        funding=[funding_row() | {"adjustedFundingRateCap": "0.02", "adjustedFundingRateFloor": "-0.020"}],
    )
    assert len(changes(first.frame, provider(again, clock).instruments().frame)) == 0


@pytest.mark.parametrize(("status", "state"), [(0, "normal"), (1, "maintenance")])
def test_the_status_of_the_venue(status, state):
    batch = provider(answers(status=status)).status()
    (row,) = batch.frame.to_dict("records")
    assert (row["venue"], row["source"], row["item"], row["state"]) == ("binance", "binance:rest", "system", state)
    assert (row["period_end"], row["available_at"], row["pit"]) == (START, START, "seen")
    assert row["detail"] == ("normal" if status == 0 else "system maintenance")
    assert (batch.gaps, batch.downloads[0].rows) == ((), 1)


@pytest.mark.parametrize(
    "answer", [(500, {}), (200, {"status": 7}), (200, {"status": True}), (200, [])], ids=["500", "7", "bool", "list"]
)
def test_a_status_that_cannot_be_read_is_a_gap(answer):
    batch = provider(answers() | {STATE_PATH: answer}).status()
    assert len(batch.frame) == 0
    (gap,) = batch.gaps
    assert (gap.reason, gap.start) == ("error", gap.end)


def test_the_licences():
    rest, archive = BinanceProvider.licences["rest"], BinanceProvider.licences["archive"]
    assert (rest.storage, rest.automated, rest.redistribute, rest.publish_charts, rest.allow_ml, rest.allow_index) == (
        "local",
        True,
        False,
        False,
        False,
        False,
    )
    assert (archive.storage, archive.redistribute, archive.publish_charts, archive.commercial) == (
        "local",
        False,
        True,
        False,
    )
    assert rest.terms_url.startswith("https://")
    assert archive.terms_url.startswith("https://")


def test_the_contract_suite_passes():
    probe = Probe(START - timedelta(days=1), START, "1h", None, None, None, None)
    checks = data_checks(provider(answers()), probe, now=datetime(2026, 12, 25, tzinfo=UTC))
    assert {check.name.split(".")[0] for check in checks} == {"instruments", "venue_status", "source"}
    assert [result for result in run_checks(checks) if not result.passed] == []


def test_the_registry_builds_it_with_the_pace_of_the_venue(project, monkeypatch):
    seen, clients = [], []

    def http(clock, limits, **options):
        seen.append(options)
        clients.append(Http(clock, limits, **options))
        return clients[-1]

    monkeypatch.setattr(registry, "Http", http)
    made = registry.build("binance", load_settings(project / "config.toml"))
    assert isinstance(made, BinanceProvider)
    assert [made._spot, made._futures] == clients  # the paced one asks the spot host
    version = BinanceProvider.licences["rest"].read_on.isoformat()
    assert seen == [{"venue_per_second": 5, "terms_version": version}, {"terms_version": version}]
    entry = registry.providers()["binance"]
    assert (entry.needs_terms, entry.tables, entry.network) == (False, ("instruments", "venue_status"), True)
    probe = entry.probe(made)
    assert probe.start < probe.end


def test_the_shipped_profile_switches_it_on():
    assert tomllib.loads(profile_text())["providers"]["binance"] == {"enabled": True}


@pytest.mark.parametrize("delivery", [0, LISTED], ids=["zero", "the listing itself"])
def test_a_delivery_that_is_not_after_the_listing_makes_the_contract_unreadable(delivery):
    broken = futures_symbol("CCCUSDT", delivery=delivery)  # trading, and the funding information does not name it
    batch = instruments(futures=[futures_symbol(), broken])
    assert sorted(batch.frame["instrument_id"]) == ["binance:perp:BBBUSDT", "binance:spot:AAAUSDT"]
    (gap,) = batch.gaps
    assert "CCCUSDT" in gap.detail


@pytest.mark.parametrize("part", ["spot", "futures", "funding"])
def test_what_occurs_twice_is_named_in_one_warning_and_the_last_one_wins(part, caplog):
    symbol = "AAAUSDT" if part == "spot" else "BBBUSDT"
    rows = {
        "spot": [spot_symbol(), spot_symbol(tick="0.5")],
        "futures": [futures_symbol(), futures_symbol() | {"marginAsset": "USDT"}],
        "funding": [funding_row(), funding_row(hours=2)],
    }[part]
    batch = instruments(**{part: rows})
    (record,) = caplog.records
    assert (record.levelno, record.getMessage().count(symbol)) == (logging.WARNING, 1)
    found = specs(batch)
    spot, perp = found["binance:spot:AAAUSDT"], found["binance:perp:BBBUSDT"]
    assert perp.funding_schedule is not None
    last = {
        "spot": spot.price_rule == Tick(Decimal("0.5")),
        "futures": perp.settle == "USDT",
        "funding": perp.funding_schedule.interval_h == 2,
    }
    assert last[part]
    assert batch.gaps == ()


def test_a_status_without_a_message_has_no_detail():
    batch = provider(answers() | {STATE_PATH: (200, {"status": 0, "msg": None})}).status()
    assert list(batch.frame["detail"]) == [""]
