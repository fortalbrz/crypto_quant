"""Dated specifications of instruments (design 6.2).

Invented instruments carry invented names; real names appear only in the tests of ``instruments.toml``.
"""

from __future__ import annotations

import dataclasses
import logging
import time
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta, timezone
from decimal import Decimal, localcontext
from types import MappingProxyType
from typing import Any

import pandas as pd
import pytest

from crypto_quant import errors, instruments
from crypto_quant.errors import AmbiguousSpecError, DataNotFoundError, SchemaError
from crypto_quant.instruments import (
    AssetMap,
    FeeSchedule,
    FundingSchedule,
    InstrumentSpec,
    Reuse,
    SignificantFigures,
    Specs,
    Tick,
    Tier,
    canonical,
    changes,
    load_asset_map,
    make_id,
    parse_id,
    standard_fees,
    to_rows,
)
from crypto_quant.models import TABLES, conform, empty_frame

D = Decimal
SECOND = timedelta(seconds=1)
DAY = timedelta(days=1)
L = datetime(2025, 3, 1, tzinfo=UTC)  # listing date
T0 = datetime(2026, 1, 1, tzinfo=UTC)  # first seen
T1 = T0 + 10 * DAY
T2 = T0 + 20 * DAY
T3 = T0 + 30 * DAY

MAP = AssetMap(
    reviewed_on=date(2026, 1, 1),
    stables=frozenset({"USDX"}),
    wrapped=MappingProxyType({"WAAA": "AAA"}),
    tradfi=frozenset({"GOLD"}),
    reused=(Reuse("venue_x", "AAAUSD", datetime(2026, 1, 1, tzinfo=UTC), 2),),
)


def make_spec(symbol: str = "AAAUSDT", **changed: Any) -> InstrumentSpec:
    """A spot instrument, with every optional field absent."""
    spec = InstrumentSpec(
        instrument_id=make_id("binance", "spot", symbol),
        venue="binance",
        symbol=symbol,
        kind="spot",
        asset_id="aaa",
        asset_class="crypto",
        base="AAA",
        quote="USDT",
        settle="USDT",
        inverse=False,
        multiplier=D(1),
        qty_unit="base",
        qty_step=D("0.01"),
        min_qty=D("0.01"),
        min_notional=D(5),
        price_rule=Tick(D("0.001")),
        calendar="24x7",
        expiry=None,
        strike=None,
        option_type=None,
        funding_schedule=None,
        fee_schedule=FeeSchedule(D("0.001"), D("0.001"), date(2026, 1, 1)),
        maintenance_tiers=(),
        valid_from=T0,
        valid_to=None,
    )
    return replace(spec, **changed)


def make_option() -> InstrumentSpec:
    """An option that uses every field and every nested value."""
    return make_spec(
        instrument_id="deribit:option:AAA-1JAN27-100-C",
        venue="deribit",
        symbol="AAA-1JAN27-100-C",
        kind="option",
        inverse=True,
        price_rule=SignificantFigures(5, 6),
        expiry=T0 + 365 * DAY,
        strike=D(100),
        option_type="C",
        funding_schedule=FundingSchedule(8, D("0.02"), D("-0.02"), None, "oracle"),
        maintenance_tiers=(Tier(D(1000), D("0.01"), D(0)), Tier(None, D("0.025"), D("15"))),
        multiplier=D("0.1234567890123456789012345678901234567891"),
    )


def rows_of(*specs: InstrumentSpec, basis: str = "venue", now: datetime = T0) -> pd.DataFrame:
    return to_rows(specs, source="synthetic:world", basis=basis, now=now)


def appended(*frames: pd.DataFrame) -> pd.DataFrame:
    return pd.concat(frames, ignore_index=True)


@pytest.fixture
def spec() -> InstrumentSpec:
    return make_spec()


@pytest.fixture
def other() -> InstrumentSpec:
    return make_spec("BBBUSDT")


# ids and decimals


def test_ids():
    assert make_id("binance", "perp", "AAAUSDT") == "binance:perp:AAAUSDT"
    assert make_id("binance", "spot", "AAAUSDT", 2) == "binance:spot:AAAUSDT#2"
    assert parse_id("binance:spot:AAAUSDT#2") == ("binance", "spot", "AAAUSDT", 2)
    assert parse_id("venue_1:token:ÄÄ-1/x") == ("venue_1", "token", "ÄÄ-1/x", 1)
    assert parse_id("binance:spot:AAA#12")[3] == 12


@pytest.mark.parametrize(
    "bad",
    [
        "binance:AAA",
        "Binance:spot:AAA",
        "binance:swap:AAA",
        "binance:spot:A:B",
        "binance:spot:A#1",
        "binance:spot:A#0",
        "binance:spot:A#02",
        "binance:spot:A#2#3",
        "binance:spot:A#",
        "binance:spot:A#\uff12",
        "binance:spot:A#2\n",
        "binance:spot:A B",
        "binance:spot:A\u00a0B",
        "binance:spot:A\x00",
        "binance:spot:",
        ":spot:AAA",
        "bin-ance:spot:AAA",
        " binance:spot:AAA",
    ],
)
def test_bad_ids(bad):
    with pytest.raises(SchemaError):
        parse_id(bad)


@pytest.mark.parametrize(
    ("venue", "kind", "symbol", "listing"),
    [
        ("binance", "spot", "A#2", 1),
        ("binance", "spot", "A:B", 1),
        ("binance", "swap", "A", 1),
        ("Binance", "spot", "A", 1),
        ("binance", "spot", "", 1),
        ("binance", "spot", "A", 0),
    ],
)
def test_make_id_refuses(venue, kind, symbol, listing):
    with pytest.raises(SchemaError):
        make_id(venue, kind, symbol, listing)


@pytest.mark.parametrize("venue", ["_a", "none", "con", "lpt9", "com1"])
def test_a_venue_that_the_store_refuses_is_no_venue_of_an_id(venue):
    with pytest.raises(SchemaError, match="no instrument id"):
        make_id(venue, "spot", "A")
    with pytest.raises(SchemaError, match="not an instrument id"):
        parse_id(f"{venue}:spot:A")


@pytest.mark.parametrize("listing", [10**5000, -(10**5000)], ids=["huge", "huge and negative"])
def test_make_id_refuses_a_listing_that_cannot_be_printed(listing):
    with pytest.raises(SchemaError, match="too large"):
        make_id("binance", "spot", "A", listing)


@pytest.mark.parametrize(
    ("raw", "text"),
    [
        ("0.01000000", "0.01"),
        ("100", "100"),
        ("1E+2", "100"),
        ("1E-8", "0.00000001"),
        ("0.000", "0"),
        ("-0", "0"),
        ("-0.00", "0"),
        ("0E+3", "0"),
        ("-1.50", "-1.5"),
        ("1234567890.123456789012345678901234567890100", "1234567890.1234567890123456789012345678901"),
    ],
)
def test_canonical(raw, text):
    value = D(raw)
    with localcontext(prec=3):
        assert canonical(value) == text


@pytest.mark.parametrize("bad", [D("NaN"), D("sNaN"), D("Infinity"), D("-Infinity"), 0.1, 1, "1", None])
def test_canonical_refuses(bad):
    with pytest.raises(SchemaError):
        canonical(bad)


# InstrumentSpec


@pytest.mark.parametrize(
    "changed",
    [
        {"venue": "deribit"},
        {"kind": "perp"},
        {"symbol": "BBBUSDT"},
        {"instrument_id": "binance:spot"},
        {"qty_step": 0.01},
        {"min_qty": D("NaN")},
        {"multiplier": D("Infinity")},
        {"strike": 100},
        {"valid_from": datetime(2026, 1, 1)},
        {"valid_from": None},
        {"valid_to": datetime(2026, 1, 1)},
        {"expiry": datetime(2026, 1, 1)},
    ],
)
def test_a_spec_is_checked_when_it_is_made(changed):
    spec = make_spec()
    with pytest.raises(SchemaError):
        replace(spec, **changed)


@pytest.mark.parametrize(
    "build",
    [
        lambda: Tick(0.01),  # pyrefly: ignore[bad-argument-type]
        lambda: FundingSchedule(8, 0.02, None, None, "mark"),  # pyrefly: ignore[bad-argument-type]
        lambda: FundingSchedule(8, None, None, D("NaN"), "mark"),
        lambda: FeeSchedule(D(0), 0.001, date(2026, 1, 1)),  # pyrefly: ignore[bad-argument-type]
        lambda: Tier(None, D("0.1"), 0),  # pyrefly: ignore[bad-argument-type]
        lambda: Tier(100.0, D("0.1"), D(0)),  # pyrefly: ignore[bad-argument-type]
    ],
)
def test_the_decimals_of_nested_values_are_checked(build):
    with pytest.raises(SchemaError):
        build()


def test_stamps_are_held_in_utc_and_values_are_compared_as_values():
    east = timezone(timedelta(hours=3))
    spec = make_spec(valid_from=T0.astimezone(east), expiry=T1.astimezone(east))
    assert spec.valid_from.utcoffset() == timedelta(0) == spec.expiry.utcoffset()  # pyrefly: ignore[missing-attribute]
    assert make_spec(qty_step=D("0.010")) == make_spec(qty_step=D("0.01"))
    with pytest.raises(dataclasses.FrozenInstanceError):
        spec.qty_step = D(1)  # pyrefly: ignore[read-only]


# rows


def test_rows_of_nothing():
    pd.testing.assert_frame_equal(
        to_rows([], source="synthetic:world", basis="venue", now=T0), empty_frame("instruments")
    )


def test_rows_carry_the_time_of_the_snapshot(spec):
    rows = rows_of(spec, now=T1)
    assert list(rows.columns) == list(TABLES["instruments"].columns)
    row = rows.iloc[0]
    assert row.first_seen_at == row.available_at == row.retrieved_at == T1
    assert (row.pit, row.source, row.valid_from, row.valid_from_basis) == ("seen", "synthetic:world", T0, "venue")
    assert row.qty_step == "0.01"
    assert row.price_rule == '{"size":"0.001"}'
    assert row.fee_schedule == '{"maker":"0.001","read_on":"2026-01-01","taker":"0.001"}'
    assert row.maintenance_tiers == "[]"
    assert pd.isna(row.funding_schedule)


def test_rows_refuse_a_wrong_basis_and_a_naive_time(spec):
    with pytest.raises(SchemaError):
        rows_of(spec, basis="guess")
    with pytest.raises(SchemaError):
        rows_of(spec, now=datetime(2026, 1, 1))


@pytest.mark.parametrize("build", [make_spec, make_option], ids=["spot", "option"])
def test_round_trip_through_parquet_is_exact(tmp_path, build):
    spec = build()
    rows_of(spec).to_parquet(tmp_path / "x.parquet")
    back = Specs(pd.read_parquet(tmp_path / "x.parquet")).only(spec.instrument_id)
    assert back == spec
    assert type(back.valid_from) is datetime
    if spec.kind == "option":
        assert str(back.multiplier) == "0.1234567890123456789012345678901234567891"
        assert type(back.expiry) is datetime


@pytest.mark.parametrize(
    "broken",
    [
        {"price_rule": '{"size":0.001}'},
        {"price_rule": "{"},
        {"price_rule": "{}"},
        {"qty_step": "a lot"},
        {"fee_schedule": "[]"},
        {"maintenance_tiers": "[1]"},
        {"funding_schedule": '{"interval_h":8}'},
    ],
)
def test_stored_text_that_cannot_be_read_is_a_schema_error(spec, broken):
    """A float in a stored text is not converted either."""
    rows = rows_of(spec).assign(**broken)
    with pytest.raises(SchemaError, match=spec.instrument_id):
        Specs(rows).at(spec.instrument_id, T0)


# changes


def test_the_same_values_written_differently_are_no_change(spec):
    again = replace(spec, qty_step=D("0.01000000"))
    assert changes(rows_of(replace(spec, qty_step=D("0.01"))), rows_of(again, now=T1)).empty


def test_nothing_stored_gives_the_snapshot(spec, other):
    snapshot = rows_of(spec, other, now=T1)
    pd.testing.assert_frame_equal(changes(empty_frame("instruments"), snapshot), snapshot)
    pd.testing.assert_frame_equal(changes(rows_of(spec), snapshot), snapshot[1:].reset_index(drop=True))
    pd.testing.assert_frame_equal(changes(rows_of(spec), empty_frame("instruments")), empty_frame("instruments"))


@pytest.mark.parametrize("build", [make_spec, make_option], ids=["spot", "option"])
def test_the_same_snapshot_later_adds_nothing(build, caplog):
    assert changes(rows_of(build()), rows_of(build(), now=T1)).empty
    assert not caplog.records


def test_the_date_of_reading_the_fees_is_no_change(spec):
    later = replace(spec, fee_schedule=replace(spec.fee_schedule, read_on=date(2026, 5, 1)))
    assert changes(rows_of(spec), rows_of(later, now=T1)).empty
    dearer = replace(spec, fee_schedule=replace(later.fee_schedule, taker=D("0.002")))
    assert len(changes(rows_of(spec), rows_of(dearer, now=T1))) == 1


def test_another_listing_date_or_basis_is_no_change(spec):
    assert changes(rows_of(spec), rows_of(replace(spec, valid_from=L), basis="first_seen", now=T1)).empty


@pytest.mark.parametrize(
    "changed",
    [
        {"qty_step": D("0.1")},
        {"asset_class": "stable"},
        {"inverse": True},
        {"expiry": T3},
        {"strike": D(1)},
        {"option_type": "P"},
        {"funding_schedule": FundingSchedule(8, None, None, None, "mark")},
        {"price_rule": SignificantFigures(5, 6)},
        {"maintenance_tiers": (Tier(None, D("0.01"), D(0)),)},
    ],
)
def test_a_change_of_any_field_adds_one_row_once(spec, changed):
    snapshot = rows_of(replace(spec, **changed), now=T1)
    new = changes(rows_of(spec), snapshot)
    assert new.valid_from.tolist() == [T1]
    assert new.valid_from_basis.tolist() == ["first_seen"]  # we know only when we saw it
    stored = appended(rows_of(spec), new)
    assert changes(stored, snapshot).empty
    assert changes(stored, rows_of(replace(spec, **changed), now=T2)).empty


def test_a_change_starts_a_row_at_the_time_it_was_seen(spec):
    new = changes(rows_of(spec), rows_of(replace(spec, qty_step=D("0.1")), now=T1))
    specs = Specs(appended(rows_of(spec), new))
    assert specs.at(spec.instrument_id, T1 - SECOND).spec.qty_step == D("0.01")
    assert specs.at(spec.instrument_id, T1).spec.qty_step == D("0.1")
    assert not specs.at(spec.instrument_id, T1).assumed
    assert specs.at(spec.instrument_id, T1 - SECOND).spec.valid_to == T1
    with pytest.raises(AmbiguousSpecError):
        specs.only(spec.instrument_id)


def test_a_change_before_the_listing_replaces_the_announced_row(spec):
    announced = rows_of(replace(spec, valid_from=T2))
    new = changes(announced, rows_of(replace(spec, valid_from=T2, qty_step=D("0.1")), now=T1))
    assert new.valid_from.tolist() == [T2]
    assert new.valid_from_basis.tolist() == ["venue"]
    stored = appended(announced, new)
    assert Specs(stored).only(spec.instrument_id).qty_step == D("0.1")
    assert changes(stored, rows_of(replace(spec, qty_step=D("0.1")), now=T3)).empty


def test_absence_from_a_snapshot_closes_nothing(spec, other):
    assert changes(rows_of(spec, other), rows_of(spec, now=T1)).empty


def test_an_ended_instrument_is_closed_and_may_come_back(spec, caplog):
    ended = rows_of(replace(spec, valid_to=T1), now=T1)
    closed = changes(rows_of(spec), ended)
    assert closed.valid_from.tolist() == [T0]
    assert closed.retrieved_at.tolist() == [T1]
    stored = appended(rows_of(spec), closed)
    assert changes(stored, rows_of(replace(spec, valid_to=T1), now=T2)).empty
    specs = Specs(stored)
    with pytest.raises(DataNotFoundError, match="ended"):
        specs.at(spec.instrument_id, T1)
    assert not specs.at(
        spec.instrument_id, T1 - SECOND
    ).assumed  # the closing row was seen later, the instrument was not
    assert specs.only(spec.instrument_id).valid_to == T1
    assert not caplog.records

    back = changes(stored, rows_of(spec, now=T2))
    assert back.valid_from.tolist() == [T2]
    assert "came back" in caplog.text
    assert spec.instrument_id in caplog.text
    stored = appended(stored, back)
    assert changes(stored, rows_of(spec, now=T3)).empty
    specs = Specs(stored)
    with pytest.raises(DataNotFoundError, match="ended"):
        specs.at(spec.instrument_id, T2 - SECOND)
    assert specs.at(spec.instrument_id, T2).spec.valid_to is None


def test_a_planned_end_closes_the_row_and_may_be_withdrawn(spec):
    planned = changes(rows_of(spec), rows_of(replace(spec, valid_to=T3), now=T1))
    assert planned.valid_from.tolist() == [T0]
    stored = appended(rows_of(spec), planned)
    assert changes(stored, rows_of(replace(spec, valid_to=T3), now=T2)).empty
    withdrawn = changes(stored, rows_of(spec, now=T2))
    assert withdrawn.valid_from.tolist() == [T2]
    specs = Specs(appended(stored, withdrawn))
    assert specs.only(spec.instrument_id).valid_to is None  # the same values before and after: one interval
    assert specs.at(spec.instrument_id, T3).spec.valid_from == T0


def test_a_change_with_a_planned_end_is_one_new_row(spec):
    snapshot = rows_of(replace(spec, qty_step=D("0.1"), valid_to=T3), now=T1)
    new = changes(rows_of(spec), snapshot)
    assert (new.valid_from.tolist(), new.valid_to.tolist()) == ([T1], [T3])
    assert changes(appended(rows_of(spec), new), snapshot.assign(retrieved_at=T2)).empty


def test_values_that_appear_after_the_end_are_not_in_force(spec):
    snapshot = rows_of(replace(spec, qty_step=D("0.1"), valid_to=T1), now=T2)
    new = changes(rows_of(spec), snapshot)
    assert new.valid_from.tolist() == [T0]
    assert new.qty_step.tolist() == ["0.01"]
    stored = appended(rows_of(spec), new)
    assert changes(stored, rows_of(replace(spec, qty_step=D("0.1"), valid_to=T1), now=T3)).empty
    specs = Specs(stored)
    assert specs.at(spec.instrument_id, T1 - SECOND).spec.qty_step == D("0.01")
    with pytest.raises(DataNotFoundError, match="ended"):
        specs.at(spec.instrument_id, T1)


@pytest.mark.parametrize("now", [T0, T1])
def test_a_snapshot_that_is_not_later_adds_nothing(spec, now, caplog):
    stored = appended(rows_of(spec), changes(rows_of(spec), rows_of(replace(spec, qty_step=D("0.1")), now=T1)))
    assert changes(stored, rows_of(replace(spec, qty_step=D("0.1")), now=now)).empty
    assert not caplog.records
    for differing in (replace(spec, qty_step=D(9)), replace(spec, qty_step=D("0.1"), valid_to=T2)):
        caplog.clear()
        assert changes(stored, rows_of(differing, now=now)).empty
        assert [record.levelno for record in caplog.records] == [logging.WARNING]
        assert spec.instrument_id in caplog.text


def test_changes_take_rows_in_any_order_with_copies(spec, other):
    new = changes(rows_of(spec), rows_of(replace(spec, qty_step=D("0.1")), now=T1))
    stored = appended(new, rows_of(other), rows_of(spec), new)
    snapshot = rows_of(replace(spec, qty_step=D("0.1")), other, now=T2)
    assert changes(stored.sample(frac=1, random_state=1), snapshot).empty


def test_a_snapshot_has_one_row_for_an_instrument(spec):
    snapshot = appended(rows_of(spec, now=T1), rows_of(spec, now=T2))
    with pytest.raises(SchemaError, match="one row"):
        changes(empty_frame("instruments"), snapshot)


def test_changes_of_5000_instruments_are_fast():
    specs = [make_spec(f"A{number:04d}USDT") for number in range(5000)]
    stored = rows_of(*specs)
    snapshot = rows_of(*[replace(s, qty_step=D("0.1")) for s in specs[:100]], *specs[100:], now=T1)
    start = time.perf_counter()
    new = changes(stored, snapshot)
    seconds = time.perf_counter() - start
    assert len(new) == 100
    assert seconds < 2


# Specs


def test_dates_outside_what_was_seen(spec):  # basis "venue": listed at L, first seen at T0
    specs = Specs(rows_of(replace(spec, valid_from=L), basis="venue", now=T0))
    assert specs.at(spec.instrument_id, T0 - DAY).assumed
    assert not specs.at(spec.instrument_id, T0).assumed
    assert specs.at(spec.instrument_id, L).spec.valid_from == L
    with pytest.raises(DataNotFoundError, match="listed"):
        specs.at(spec.instrument_id, L - SECOND)


def test_unknown_listing_date_is_assumed_not_refused(spec):
    found = Specs(rows_of(spec, basis="first_seen", now=T0)).at(spec.instrument_id, T0 - 900 * DAY)
    assert found.assumed
    assert found.spec.valid_from == T0


def test_an_instrument_already_ended_when_first_seen(spec):
    specs = Specs(rows_of(replace(spec, valid_to=T0 - DAY), basis="first_seen"))
    with pytest.raises(DataNotFoundError, match="ended"):
        specs.at(spec.instrument_id, T0)


def test_an_unknown_instrument(spec):
    specs = Specs(rows_of(spec))
    with pytest.raises(DataNotFoundError, match="binance:spot:ZZZ"):
        specs.at("binance:spot:ZZZ", T0)
    with pytest.raises(DataNotFoundError):
        specs.only("binance:spot:ZZZ")
    with pytest.raises(DataNotFoundError):
        Specs(empty_frame("instruments")).only(spec.instrument_id)


def test_a_naive_time_is_refused(spec):
    with pytest.raises(SchemaError):
        Specs(rows_of(spec)).at(spec.instrument_id, datetime(2026, 1, 1))


def test_specs_take_versions_and_copies_in_any_order(spec, other):
    closed = changes(rows_of(spec), rows_of(replace(spec, valid_to=T1), now=T1))
    rows = appended(closed, rows_of(other), rows_of(spec), closed, rows_of(spec)).sample(frac=1, random_state=3)
    before = rows.copy()
    specs = Specs(rows)
    assert specs.only(spec.instrument_id).valid_to == T1
    assert specs.only(other.instrument_id) == other
    pd.testing.assert_frame_equal(rows, before)


def test_assumed_looks_at_the_first_time_a_row_was_seen(spec):
    stored = appended(rows_of(spec, now=T0), rows_of(replace(spec, valid_to=T2), now=T1))
    assert not Specs(stored).at(spec.instrument_id, T0).assumed


def test_rows_seen_later_change_only_the_end_of_an_interval(spec):
    """Look-ahead: what was in force at ``t`` does not depend on rows seen after ``t``, except ``valid_to``."""
    first = rows_of(replace(spec, valid_from=L), now=T0)
    stored = first
    for snapshot in (
        rows_of(replace(spec, qty_step=D("0.1")), now=T1),
        rows_of(replace(spec, qty_step=D("0.1"), valid_to=T2), now=T2),
        rows_of(replace(spec, qty_step=D("0.5")), now=T3),
    ):
        stored = appended(stored, changes(stored, snapshot))
    assert len(stored) == 4
    for t in (L, T0 - DAY, T0, T1 - SECOND, T1, T2 - SECOND):
        then = Specs(stored[stored.retrieved_at <= max(t, T0)]).at(spec.instrument_id, t)
        now = Specs(stored).at(spec.instrument_id, t)
        assert now.assumed == then.assumed
        assert replace(now.spec, valid_to=None) == replace(then.spec, valid_to=None)


# the shipped file


def test_asset_classes():  # on a map built here: one coin of each list and one of none
    assert [MAP.asset_class(a) for a in ("USDX", "WAAA", "GOLD", "AAA")] == ["stable", "wrapped", "tradfi", "crypto"]


def test_listing_of_a_reused_symbol_of_a_map():
    start = datetime(2026, 1, 1, tzinfo=UTC)
    assert MAP.listing("venue_x", "AAAUSD", start - SECOND) == 1
    assert MAP.listing("venue_x", "AAAUSD", start) == 2
    assert MAP.listing("venue_y", "AAAUSD", start) == MAP.listing("venue_x", "BBBUSD", start) == 1
    with pytest.raises(SchemaError):
        MAP.listing("venue_x", "AAAUSD", datetime(2026, 1, 1))


def test_reused_symbol():
    names = load_asset_map()
    assert names.listing("binance", "LUNAUSDT", datetime(2022, 5, 1, tzinfo=UTC)) == 1
    assert names.listing("binance", "LUNAUSDT", datetime(2022, 6, 1, tzinfo=UTC)) == 2


def test_the_shipped_lists():
    names = load_asset_map()
    assert load_asset_map() is names
    assert date(2026, 12, 24) <= names.reviewed_on
    assert [names.asset_class(a) for a in ("USDT", "USDC", "WBTC", "WETH", "PAXG", "BTC", "ETH")] == [
        "stable",
        "stable",
        "wrapped",
        "wrapped",
        "tradfi",
        "crypto",
        "crypto",
    ]
    assert "USD1" in names.stables
    assert not names.stables & names.tradfi
    assert not (names.stables | names.tradfi) & set(names.wrapped)
    assert not set(names.wrapped.values()) & set(names.wrapped)  # each wraps an asset that wraps nothing
    assert all(a == a.upper() for a in (*names.stables, *names.tradfi, *names.wrapped, *names.wrapped.values()))
    assert names.wrapped["WBTC"] == "BTC"
    with pytest.raises(TypeError):
        names.wrapped["AAA"] = "BBB"  # pyrefly: ignore[unsupported-operation]
    assert isinstance(names.stables, frozenset)
    assert isinstance(names.reused, tuple)


@pytest.mark.parametrize(
    ("venue", "kind", "maker", "taker"),
    [
        ("binance", "spot", "0.001", "0.001"),
        ("binance", "perp", "0.0002", "0.0005"),
        ("binance", "future", "0.0002", "0.0005"),
        ("deribit", "spot", "0.0002", "0.0005"),
        ("deribit", "perp", "0.00015", "0.00035"),
        ("deribit", "future", "0.00015", "0.00035"),
    ],
)
def test_standard_fees(venue, kind, maker, taker):
    fees = standard_fees(venue, kind)
    assert (fees.maker, fees.taker) == (D(maker), D(taker))
    assert fees.read_on == date(2026, 12, 24)
    assert standard_fees(venue, kind) is fees


@pytest.mark.parametrize(("venue", "kind"), [("binance", "option"), ("deribit", "token"), ("venue_x", "spot")])
def test_fees_of_an_unknown_pair(venue, kind):
    with pytest.raises(DataNotFoundError):
        standard_fees(venue, kind)


def test_the_public_names():
    assert "AmbiguousSpecError" in errors.__all__
    assert issubclass(AmbiguousSpecError, errors.CryptoQuantError)
    assert all(hasattr(instruments, name) for name in instruments.__all__)


def test_conform_accepts_the_rows_of_an_option():
    rows = rows_of(make_option())
    pd.testing.assert_frame_equal(conform("instruments", rows), rows)


# answers from what was seen at each time, one instrument at a time


def day(number: int) -> datetime:
    return T0 + number * DAY


def recorded(*snapshots: tuple[int, InstrumentSpec], basis: str = "venue") -> pd.DataFrame:
    """A store that was fed the snapshots ``(day, specification)``."""
    stored = empty_frame("instruments")
    for number, spec in snapshots:
        stored = appended(stored, changes(stored, rows_of(spec, basis=basis, now=day(number))))
    return stored


def step_at(specs: Specs, number: float, spec: InstrumentSpec) -> tuple[Decimal, bool]:
    found = specs.at(spec.instrument_id, day(number))  # pyrefly: ignore[bad-argument-type]
    return found.spec.qty_step, found.assumed


def test_a_later_version_of_a_key_does_not_reach_into_the_past():
    spec = make_spec(valid_from=day(-100))
    one = replace(spec, qty_step=D(1))
    early = recorded((0, spec), (10, one))
    late = recorded((20, one))
    specs = Specs(appended(late, early))
    assert step_at(specs, 5, spec) == (D("0.01"), False)
    assert step_at(specs, 12, spec) == (D(1), False)
    assert step_at(specs, -50, spec) == (D("0.01"), True)


@pytest.mark.parametrize(
    "broken",
    [
        {"fee_schedule": "{"},
        {"price_rule": "[]"},
        {"qty_step": "a lot"},
        {"instrument_id": "binance:spot"},
        {"inverse": None},
        {"valid_from_basis": None},
        {"valid_from_basis": "guess"},
    ],
    ids=str,
)
def test_one_bad_row_stops_only_its_instrument(spec, other, broken, caplog):
    stored = appended(rows_of(spec).assign(**broken), rows_of(other))
    bad = broken.get("instrument_id", spec.instrument_id)
    specs = Specs(stored)
    assert specs.only(other.instrument_id) == other
    assert specs.at(other.instrument_id, T0).spec == other
    for _ in range(2):
        with pytest.raises(SchemaError, match=bad):
            specs.at(bad, T0)
        with pytest.raises(SchemaError, match=bad):
            specs.only(bad)
    snapshot = rows_of(spec, replace(other, qty_step=D(1)), now=T1)
    new = changes(stored, snapshot)
    assert other.instrument_id in new.instrument_id.tolist()
    assert changes(appended(stored, new), snapshot.assign(retrieved_at=T2)).empty


def test_a_stored_fee_schedule_that_cannot_be_read_counts_as_different(spec, caplog):
    stored = rows_of(spec).assign(fee_schedule="{")
    new = changes(stored, rows_of(spec, now=T1))
    assert new.fee_schedule.tolist() == rows_of(spec).fee_schedule.tolist()
    assert spec.instrument_id in caplog.text
    assert changes(appended(stored, new), rows_of(spec, now=T2)).empty


@pytest.mark.parametrize(
    "build",
    [
        lambda: FeeSchedule(D(0), D(0), datetime(2026, 1, 1, tzinfo=UTC)),
        lambda: SignificantFigures(5.0, 6),  # pyrefly: ignore[bad-argument-type]
        lambda: SignificantFigures(5, True),
        lambda: SignificantFigures(D(5), 6),  # pyrefly: ignore[bad-argument-type]
        lambda: FundingSchedule(8.0, None, None, None, "mark"),  # pyrefly: ignore[bad-argument-type]
        lambda: make_spec(maintenance_tiers=[Tier(None, D(0), D(0))]),
        lambda: make_spec(maintenance_tiers=(None,)),
        lambda: make_spec(price_rule=None),
        lambda: make_id("binance", "spot", "AAA", True),
        lambda: make_id("binance", "spot", "AAA", 2.0),  # pyrefly: ignore[bad-argument-type]
        lambda: parse_id(None),  # pyrefly: ignore[bad-argument-type]
        lambda: parse_id(7),  # pyrefly: ignore[bad-argument-type]
        lambda: parse_id("binance:spot:AAA#" + "9" * 5000),
    ],
)
def test_what_could_not_be_read_back_is_refused_when_made(build):
    with pytest.raises(SchemaError):
        build()


def test_an_instrument_that_comes_back_with_a_planned_end_keeps_its_closed_period(caplog):
    spec = make_spec(valid_from=L)
    back = replace(spec, valid_to=day(60))
    specs = Specs(recorded((0, spec), (10, replace(spec, valid_to=day(10))), (20, back)))
    assert "came back" in caplog.text
    for number in (12, 19):
        with pytest.raises(DataNotFoundError, match="ended"):
            specs.at(spec.instrument_id, day(number))
    assert step_at(specs, 9, spec) == (D("0.01"), False)
    assert specs.at(spec.instrument_id, day(20)).spec.valid_to == day(60)
    with pytest.raises(DataNotFoundError, match="ended"):
        specs.at(spec.instrument_id, day(60))


def test_a_listing_moved_earlier_is_recorded():
    spec = make_spec(valid_from=day(9))
    specs = Specs(recorded((0, spec), (3, replace(spec, valid_from=day(5)))))
    assert step_at(specs, 7, spec) == (D("0.01"), False)
    with pytest.raises(DataNotFoundError, match="listed"):
        specs.at(spec.instrument_id, day(4))


def test_a_delayed_listing_is_recorded():
    spec = make_spec(valid_from=day(5))
    later = replace(spec, valid_from=day(9))
    stored = recorded((0, spec), (4, later))
    assert changes(stored, rows_of(later, now=day(5))).empty
    specs = Specs(stored)
    for number in (6, 8):
        with pytest.raises(DataNotFoundError):
            specs.at(spec.instrument_id, day(number))
    assert step_at(specs, 9, spec) == (D("0.01"), False)
    assert specs.only(spec.instrument_id).valid_from == day(9)


def test_a_delay_told_after_the_old_date_keeps_what_was_seen():
    spec = make_spec(valid_from=day(5))
    specs = Specs(recorded((0, spec), (7, replace(spec, valid_from=day(9)))))
    assert step_at(specs, 6, spec) == (D("0.01"), False)
    with pytest.raises(DataNotFoundError, match="ended"):
        specs.at(spec.instrument_id, day(7))
    assert step_at(specs, 9, spec) == (D("0.01"), False)
    with pytest.raises(AmbiguousSpecError):
        specs.only(spec.instrument_id)


def test_a_relisting_announced_ahead_starts_on_its_date():
    spec = make_spec(valid_from=L)
    again = replace(spec, valid_from=day(20))
    specs = Specs(recorded((0, spec), (5, replace(spec, valid_to=day(5))), (10, again)))
    for number in (12, 19):
        with pytest.raises(DataNotFoundError, match="ended"):
            specs.at(spec.instrument_id, day(number))
    assert step_at(specs, 20, spec) == (D("0.01"), False)


def test_an_end_told_afterwards_empties_the_time_until_it_was_told():
    spec = make_spec(valid_from=L)
    stored = recorded((0, spec), (5, replace(spec, qty_step=D(1))), (10, replace(spec, valid_to=day(3))), (20, spec))
    specs = Specs(stored)
    assert step_at(specs, 2, spec) == (D("0.01"), False)
    for number in (3, 7, 15):  # day 7 too, although a snapshot of day 5 showed the instrument
        with pytest.raises(DataNotFoundError, match="ended"):
            specs.at(spec.instrument_id, day(number))
    assert step_at(specs, 20, spec) == (D("0.01"), False)


def test_the_interval_of_equal_values_is_one():
    spec = make_spec(valid_from=L)
    later = replace(spec, fee_schedule=replace(spec.fee_schedule, read_on=date(2026, 3, 1)))
    stored = appended(rows_of(spec), rows_of(later, now=T1))
    assert Specs(stored).only(spec.instrument_id).valid_from == L
    assert Specs(stored).only(spec.instrument_id).valid_to is None


def test_specs_of_5000_instruments_are_fast():
    specs = [make_spec(f"A{number:04d}USDT") for number in range(5000)]
    rows = rows_of(*specs)
    start = time.perf_counter()
    read = Specs(rows)
    for spec in specs:
        read.at(spec.instrument_id, T0)
    assert time.perf_counter() - start < 5


def test_before_the_first_sight_is_the_first_interval(spec):
    """An instrument whose listing date is unknown: the answer does not reach past the later versions."""
    changed = replace(spec, qty_step=D("0.1"))
    specs = Specs(recorded((0, spec), (10, changed), basis="first_seen"))
    before = specs.at(spec.instrument_id, day(-30))
    assert (before.spec.qty_step, before.spec.valid_to, before.assumed) == (D("0.01"), day(10), True)


def test_what_was_seen_by_then_decides_that_it_was_not_listed():
    spec = make_spec(valid_from=day(9))
    specs = Specs(recorded((0, spec), (7, replace(spec, valid_from=day(5)))))
    with pytest.raises(DataNotFoundError, match="listed"):
        specs.at(spec.instrument_id, day(6))
    assert step_at(specs, 7, spec) == (D("0.01"), False)


@pytest.mark.parametrize("end", [0, -1])
def test_before_the_first_sight_of_an_instrument_that_had_ended_are_its_own_values(spec, end):
    """Seen first when it had ended, and back later with other values: before all of it, the values seen first."""
    ended = replace(spec, valid_to=day(end))
    back = replace(spec, qty_step=D("0.1"))
    specs = Specs(recorded((0, ended), (7, back), basis="first_seen"))
    before = specs.at(spec.instrument_id, day(-30))
    assert (before.spec.qty_step, before.spec.valid_to, before.assumed) == (D("0.01"), day(end), True)
    assert before.spec.valid_to is not None
    assert before.spec.valid_from <= before.spec.valid_to
    with pytest.raises(AmbiguousSpecError):
        specs.only(spec.instrument_id)


def test_an_instrument_seen_only_after_it_had_ended_has_no_inverted_interval(spec):
    specs = Specs(recorded((0, replace(spec, valid_to=day(-1))), basis="first_seen"))
    found = specs.only(spec.instrument_id)
    assert (found.valid_from, found.valid_to) == (day(-1), day(-1))


def test_a_life_that_had_ended_and_came_back_with_the_same_values_is_one(spec):
    specs = Specs(recorded((0, replace(spec, valid_to=day(0))), (7, spec), basis="first_seen"))
    before = specs.at(spec.instrument_id, day(-30))
    assert before.spec == specs.only(spec.instrument_id)
    assert (before.spec.valid_from, before.assumed) == (day(7), True)
