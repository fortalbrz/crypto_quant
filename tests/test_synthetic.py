"""The invented market: deterministic, point in time, and every hole in a gap."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from pandas.testing import assert_frame_equal, assert_series_equal

from crypto_quant.backend import array_module
from crypto_quant.errors import DataNotFoundError, SchemaError
from crypto_quant.instruments import InstrumentSpec, Specs
from crypto_quant.models import conform
from crypto_quant.providers import base
from crypto_quant.providers.synthetic import SyntheticProvider, World
from crypto_quant.special import norm_cdf

D0 = datetime(2024, 1, 1, tzinfo=UTC)
DAY = timedelta(days=1)
HOUR = timedelta(hours=1)
NOW = D0 + 81 * DAY


class Fixed:
    def __init__(self, instant):
        self.instant = instant

    def now(self):
        return self.instant


def make(seed=20260101, now=NOW, days=90):
    return SyntheticProvider(World(seed, days=days), Fixed(now))


@pytest.fixture(scope="module")
def world():
    return World(20260101)


@pytest.fixture(scope="module")
def provider(world):
    return SyntheticProvider(world, Fixed(NOW))


@pytest.fixture(scope="module")
def specs(provider):
    return Specs(provider.instruments().frame)


def spec(specs, name, when=D0 + 8 * DAY) -> InstrumentSpec:
    return specs.at(f"synthetic:{name}", when).spec


@pytest.fixture(scope="module")
def aaa(specs):
    return spec(specs, "spot:AAAUSDX")


@pytest.fixture(scope="module")
def perp(specs):
    return spec(specs, "perp:AAAUSDX")


def between(frame, start, end, column="period_start"):
    return frame[(frame[column] >= start) & (frame[column] < end)].reset_index(drop=True)


def holes(batch):
    return [(g.start, g.end, g.reason) for g in batch.gaps]


def test_the_provider_follows_its_protocols(provider):
    for protocol in (
        base.InstrumentSource,
        base.BarSource,
        base.FundingSource,
        base.OpenInterestSource,
        base.OptionChainSource,
        base.TradeSource,
        base.SeriesSource,
        base.StatusSource,
    ):
        assert isinstance(provider, protocol), protocol
    assert provider.name == "synthetic"
    licence = provider.licences["world"]
    assert all(
        getattr(licence, name)
        for name in (
            "redistribute",
            "publish_charts",
            "allow_ml",
            "allow_index",
            "commercial",
            "share_models",
            "automated",
        )
    )
    assert (licence.storage, licence.read_on) == ("allowed", date(2026, 12, 25))
    assert licence.terms_url == "https://github.com/fortalbrz/crypto_quant/blob/main/LICENSE"


def every_batch(provider, specs):
    window = (D0 + 9 * DAY, D0 + 12 * DAY)
    perp = spec(specs, "perp:AAAUSDX")
    option = next(i for i in provider.instruments().frame["instrument_id"] if ":option:" in i)
    return {
        "instruments": provider.instruments(),
        "bars": provider.bars(perp, "trade", "1h", *window),
        "funding": provider.funding(perp, *window),
        "open_interest": provider.open_interest(perp, *window),
        "option_quotes": provider.option_chain("AAA"),
        "trades": provider.trades(perp, *window),
        "trades of options": provider.trades("AAA", *window),
        "trades of an option": provider.trades(spec(specs, option.split(":", 1)[1]), D0, NOW),
        "series": provider.series("USDX-USD", *window),
        "venue_status": provider.status(),
    }


def test_every_table_passes_its_schema(provider, specs):
    for name, batch in every_batch(provider, specs).items():
        table = name.split(" ")[0]
        table = "trades" if name.startswith("trades") else table
        assert len(batch.frame) > 0, name
        assert_frame_equal(batch.frame, conform(table, batch.frame))
        assert set(batch.frame["source"]) == {"synthetic:world"}, name


def test_times_are_honest(provider, specs):
    for name, batch in every_batch(provider, specs).items():
        frame = batch.frame
        assert (frame["available_at"] <= NOW).all(), name
        assert (frame["retrieved_at"] == NOW).all(), name
        assert (frame["first_seen_at"] == NOW).all(), name
        if "period_end" in frame:
            assert (frame["period_end"] <= frame["available_at"]).all(), name
    bars = every_batch(provider, specs)["bars"].frame
    assert (bars["available_at"] == bars["period_end"]).all()
    assert set(bars["pit"]) == {"rule"}
    assert bars["is_final"].all()


def test_bars_are_consistent(provider, specs, aaa, perp):
    for one in (aaa, perp, spec(specs, "future:AAAUSDX-240331")):
        bars = provider.bars(one, "trade", "1h", D0, NOW).frame
        assert (bars[["open", "high", "low", "close"]] > 0).all().all()
        assert (bars["low"] <= bars[["open", "close"]].min(axis=1)).all()
        assert (bars["high"] >= bars[["open", "close"]].max(axis=1)).all()
        assert bars["volume_base"].gt(0).all()
        assert bars["trades"].gt(0).all()


@pytest.mark.parametrize("price_type", ["mark", "index"])
def test_perpetuals_have_mark_and_index_bars_and_spot_has_not(price_type, provider, aaa, perp):
    bars = provider.bars(perp, price_type, "1h", D0, D0 + DAY).frame
    assert len(bars) == 24
    assert bars["volume_base"].isna().all()
    assert bars["trades"].isna().all()
    none = provider.bars(aaa, price_type, "1h", D0, D0 + DAY)
    assert none.frame.empty
    assert holes(none) == [(D0, D0 + DAY, "empty")]


@pytest.mark.parametrize(("price_type", "interval"), [("trade", "1d"), ("premium", "1h"), ("last", "1h")])
def test_what_the_world_does_not_have_is_refused(price_type, interval, provider, aaa):
    with pytest.raises(SchemaError, match="synthetic"):
        provider.bars(aaa, price_type, interval, D0, D0 + DAY)


@pytest.mark.parametrize("method", ["bars", "funding", "open_interest", "trades", "series"])
def test_a_window_without_zone_or_reversed_is_refused(method, provider, perp):
    def ask(start, end):
        if method == "bars":
            return provider.bars(perp, "trade", "1h", start, end)
        if method == "series":
            return provider.series("USDX-USD", start, end)
        return getattr(provider, method)(perp, start, end)

    naive = datetime(2024, 1, 2)
    for start, end in ((naive, D0 + DAY), (D0, naive), (D0 + DAY, D0)):
        with pytest.raises(SchemaError):
            ask(start, end)
    empty = ask(D0 + DAY, D0 + DAY)
    assert empty.frame.empty
    assert empty.gaps == ()


def test_the_window_asked_for_never_changes_a_value(provider, aaa):
    whole = provider.bars(aaa, "trade", "1h", D0, D0 + 30 * DAY).frame
    part = provider.bars(aaa, "trade", "1h", D0 + 7 * DAY, D0 + 8 * DAY).frame
    assert_frame_equal(part, between(whole, D0 + 7 * DAY, D0 + 8 * DAY))


def test_two_halves_equal_the_whole(provider, specs):
    cut = D0 + 30 * DAY + HOUR / 2
    for one in (spec(specs, "perp:BBBUSDX"), spec(specs, "perp:AAAUSDX")):
        for method, column in (("funding", "period_end"), ("open_interest", "period_end"), ("trades", "period_end")):
            ask = getattr(provider, method)
            whole = ask(one, D0 + 29 * DAY, D0 + 32 * DAY).frame
            halves = pd.concat(
                [ask(one, D0 + 29 * DAY, cut).frame, ask(one, cut, D0 + 32 * DAY).frame], ignore_index=True
            )
            assert len(whole) > 0
            assert_frame_equal(conform(method, halves), whole)
            assert whole[column].between(D0 + 29 * DAY, D0 + 32 * DAY, inclusive="left").all()


def closes(world):
    provider = SyntheticProvider(world, Fixed(NOW))
    one = spec(Specs(provider.instruments().frame), "spot:AAAUSDX")
    return provider.bars(one, "trade", "1h", D0, D0 + 30 * DAY).frame["close"]


def test_same_seed_same_world_other_seed_other_world():
    assert closes(World(1)).equals(closes(World(1)))
    assert not closes(World(1)).equals(closes(World(2)))


def test_the_world_has_one_stored_value(provider, aaa):
    # The same on Windows and Linux to 12 digits; a change of the draws changes it.
    bars = provider.bars(aaa, "trade", "1h", D0 + 50 * DAY, D0 + 50 * DAY + HOUR).frame
    assert bars["close"].tolist() == pytest.approx([STORED_CLOSE], rel=1e-12)


def test_the_outage_is_a_gap_not_a_zero(provider, aaa):
    batch = provider.bars(aaa, "trade", "1h", D0 + 10 * DAY, D0 + 11 * DAY)
    assert len(batch.frame) == 21
    assert [(g.start.hour, g.end.hour, g.reason) for g in batch.gaps] == [(5, 8, "empty")]


@pytest.mark.parametrize("method", ["open_interest", "trades"])
def test_the_outage_is_also_a_hole_in_the_other_tables(method, provider, perp):
    batch = getattr(provider, method)(perp, D0 + 10 * DAY, D0 + 11 * DAY)
    assert not batch.frame["period_end"].between(D0 + 10 * DAY + 5 * HOUR, D0 + 10 * DAY + 8 * HOUR, "left").any()
    assert holes(batch) == [(D0 + 10 * DAY + 5 * HOUR, D0 + 10 * DAY + 8 * HOUR, "empty")]


def test_the_venue_status_shows_the_outage(provider):
    status = provider.status().frame
    states = list(zip(status["period_end"], status["state"], strict=True))
    assert states == [(D0, "ok"), (D0 + 10 * DAY + 5 * HOUR, "down"), (D0 + 10 * DAY + 8 * HOUR, "ok")]
    early = make(now=D0 + 10 * DAY + 6 * HOUR).status().frame
    assert early["state"].tolist() == ["ok", "down"]


def test_before_the_listing_is_a_gap(provider, aaa):
    batch = provider.bars(aaa, "trade", "1h", D0 - DAY, D0)
    assert batch.frame.empty
    assert holes(batch) == [(D0 - DAY, D0, "empty")]
    across = provider.bars(aaa, "trade", "1h", D0 - DAY, D0 + DAY)
    assert len(across.frame) == 24
    assert holes(across) == [(D0 - DAY, D0, "empty")]


def test_after_the_end_of_an_instrument_the_gap_says_retired(provider, specs):
    ccc = spec(specs, "perp:CCCUSDX")
    assert ccc.valid_to == D0 + 60 * DAY
    batch = provider.bars(ccc, "trade", "1h", D0 + 59 * DAY, D0 + 62 * DAY)
    assert len(batch.frame) == 24
    assert holes(batch) == [(D0 + 60 * DAY, D0 + 62 * DAY, "retired")]
    funding = provider.funding(ccc, D0 + 59 * DAY, D0 + 62 * DAY)
    assert funding.frame["period_end"].max() == D0 + 60 * DAY
    assert [(g.reason, g.end) for g in funding.gaps] == [("retired", D0 + 62 * DAY)]
    assert funding.gaps[0].start > D0 + 60 * DAY


def test_an_end_that_is_still_ahead_is_not_known(specs):
    early = make(now=D0 + 50 * DAY)
    ccc = Specs(early.instruments().frame).only("synthetic:perp:CCCUSDX")
    assert ccc.valid_to is None
    batch = early.bars(ccc, "trade", "1h", D0 + 49 * DAY, D0 + 62 * DAY)
    assert holes(batch) == [(D0 + 50 * DAY, D0 + 62 * DAY, "empty")]


def test_a_symbol_is_used_again_for_another_coin(provider, specs):
    old = spec(specs, "spot:DDDUSDX")
    new = specs.only("synthetic:spot:DDDUSDX#2")
    assert (old.valid_to, new.valid_from) == (D0 + 20 * DAY, D0 + 35 * DAY)
    assert old.asset_id != new.asset_id
    batch = provider.bars(new, "trade", "1h", D0 + 34 * DAY, D0 + 36 * DAY)
    assert len(batch.frame) == 24
    assert holes(batch) == [(D0 + 34 * DAY, D0 + 35 * DAY, "empty")]


def test_after_the_clock_is_a_gap(provider, aaa):
    batch = provider.bars(aaa, "trade", "1h", NOW - DAY, NOW + DAY)
    assert len(batch.frame) == 24
    assert holes(batch) == [(NOW, NOW + DAY, "empty")]
    early = make(now=D0 + DAY + HOUR / 2)
    batch = early.bars(aaa, "trade", "1h", D0, D0 + 2 * DAY)
    assert len(batch.frame) == 24  # the hour that the clock is in is not complete
    assert holes(batch) == [(D0 + DAY, D0 + 2 * DAY, "empty")]


def test_far_windows_give_no_row_and_a_gap(provider, perp):
    for start in (datetime(1, 1, 1, tzinfo=UTC), datetime(9999, 1, 1, tzinfo=UTC)):
        for method in ("funding", "open_interest", "trades"):
            batch = getattr(provider, method)(perp, start, start + DAY)
            assert batch.frame.empty
            assert [g.reason for g in batch.gaps] == ["empty"]
    whole = provider.bars(perp, "trade", "1h", datetime(1, 1, 1, tzinfo=UTC), datetime(9999, 12, 31, tzinfo=UTC))
    assert len(whole.frame) == 81 * 24 - 3
    assert [g.reason for g in whole.gaps] == ["empty", "empty", "empty"]


def test_quiet_hours_in_trades_are_no_gap(provider, perp):
    batch = provider.trades(perp, D0 + DAY, D0 + 9 * DAY)
    hours = batch.frame["period_end"].dt.floor("h").nunique()
    assert 0 < hours < 8 * 24
    assert batch.gaps == ()


def test_a_block_trade_is_known_eight_hours_late(provider, perp):
    frame = provider.trades(perp, D0, NOW).frame
    blocks = frame[frame["is_block"]]
    assert len(blocks) > 0
    assert (blocks["available_at"] == blocks["period_end"] + 8 * HOUR).all()
    plain = frame[~frame["is_block"]]
    assert (plain["available_at"] == plain["period_end"]).all()
    first = blocks.iloc[0]
    early = make(now=first["period_end"].to_pydatetime() + HOUR)
    seen = early.trades(perp, D0, NOW).frame
    assert first["venue_trade_id"] not in set(seen["venue_trade_id"])


def test_the_trades_of_an_asset_are_those_of_its_options(provider, specs):
    every = provider.trades("AAA", D0, NOW).frame
    assert len(every) > 0
    assert every["instrument_id"].str.contains(":option:AAA-").all()
    assert set(every["price_unit"]) == {"AAA"}
    assert every[["iv", "mark", "index_price"]].notna().all().all()
    one = every["instrument_id"].iloc[0]
    alone = provider.trades(spec(specs, one.split(":", 1)[1]), D0, NOW).frame
    assert_frame_equal(alone, every[every["instrument_id"] == one].reset_index(drop=True))


def test_an_asset_without_options_has_no_option_trades(provider):
    batch = provider.trades("BBB", D0, D0 + DAY)
    assert batch.frame.empty
    assert [g.reason for g in batch.gaps] == ["empty"]
    chain = provider.option_chain("BBB")
    assert chain.frame.empty
    assert holes(chain) == [(NOW, NOW, "empty")]


def test_funding_has_one_stamp_for_each_interval(provider, specs):
    bbb = spec(specs, "perp:BBBUSDX")
    frame = provider.funding(bbb, D0, D0 + 32 * DAY).frame
    stamps = frame["period_end"]
    assert stamps.iloc[0] == D0 + 8 * HOUR
    assert ((stamps.diff().dropna() / HOUR) == frame["interval_h"].iloc[1:]).all()
    assert frame[frame["period_end"] <= D0 + 30 * DAY]["interval_h"].unique().tolist() == [8]
    assert frame[frame["period_end"] > D0 + 30 * DAY]["interval_h"].unique().tolist() == [4]
    assert set(frame["kind"]) == {"realised"}
    assert frame[["rate", "ref_price"]].notna().all().all()


@pytest.mark.parametrize("asset", ["AAA", "BBB", "CCC"])
def test_funding_is_on_the_mark_that_was_known_at_its_stamp(asset, provider, specs):
    one = spec(specs, f"perp:{asset}USDX")
    funding = provider.funding(one, D0, NOW).frame
    mark = provider.bars(one, "mark", "1h", D0, NOW).frame
    both = funding.merge(mark[["period_end", "close"]], on="period_end")  # no bar while the venue was down
    assert len(both) >= len(funding) - 1 > 100
    assert_series_equal(both["ref_price"], both["close"], check_names=False)


def schedules(provider, asset):
    frame = provider.instruments().frame
    one = frame[frame["instrument_id"] == f"synthetic:perp:{asset}USDX"].sort_values("valid_from")
    specs = Specs(frame)
    found = [specs.at(row.instrument_id, row.valid_from).spec.funding_schedule for row in one.itertuples()]
    return [schedule for schedule in found if schedule]


def test_funding_interval_change_starts_a_specification(provider):
    assert [r.interval_h for r in schedules(provider, "BBB")] == [8, 4]
    assert [r.interval_h for r in schedules(make(now=D0 + 10 * DAY), "BBB")] == [8]


def test_a_spot_has_no_funding_and_no_open_interest(provider, aaa):
    for method in ("funding", "open_interest"):
        batch = getattr(provider, method)(aaa, D0, D0 + DAY)
        assert batch.frame.empty
        assert [g.reason for g in batch.gaps] == ["empty"]


def test_open_interest_is_hourly(provider, perp):
    frame = provider.open_interest(perp, D0, D0 + DAY).frame
    assert frame["period_end"].tolist() == [D0 + h * HOUR for h in range(1, 24)]
    assert (frame["oi_base"] > 0).all()


def test_usdx_falls_on_day_45_and_every_pair_shows_it(provider, aaa):
    series = provider.series("USDX-USD", D0 + 40 * DAY, D0 + 50 * DAY).frame
    low = series.loc[series["value"].idxmin()]
    assert low["value"] == pytest.approx(0.90, abs=1e-12)
    assert D0 + 45 * DAY <= low["period_end"] < D0 + 46 * DAY
    assert series["value"].iloc[0] == pytest.approx(1, abs=0.01)
    assert series["value"].iloc[-1] == pytest.approx(1, abs=0.01)
    bars = provider.bars(aaa, "trade", "1h", D0 + 44 * DAY, D0 + 46 * DAY).frame
    usd = (
        bars["close"].to_numpy()
        * provider.series("USDX-USD", D0 + 44 * DAY, D0 + 46 * DAY + HOUR).frame["value"].to_numpy()[1:]
    )
    # The dollar price moves as ever; the pair jumps with the dollar value of USDX.
    assert np.abs(np.diff(np.log(usd))).max() < 0.05
    assert bars["close"].max() / bars["close"].iloc[0] > 1.05


@pytest.fixture(scope="module")
def chain(provider):
    return provider.option_chain("AAA").frame


def terms(chain):
    parts = chain["instrument_id"].str.rsplit("-", n=3, expand=True)
    expiry = pd.to_datetime(parts[1], format="%y%m%d", utc=True)
    return expiry, parts[2].astype(float), parts[3]


def parity_error(chain):
    expiry, strike, side = terms(chain)
    table = chain.assign(expiry=expiry, strike=strike, side=side)
    wide = table.pivot(index=["expiry", "strike"], columns="side", values=["mark", "forward"])
    gap = 1 - wide["forward"]["C"].index.get_level_values("strike") / wide["forward"]["C"]
    return (wide["mark"]["C"] - wide["mark"]["P"] - gap).abs()


def test_the_chain_holds_the_expiries_that_are_alive(provider, chain):
    assert len(chain) == 2 * 9 * 2
    expiry, strike, side = terms(chain)
    assert sorted(expiry.unique()) == [D0 + 90 * DAY, D0 + 120 * DAY]
    assert strike.nunique() == 9
    assert set(side) == {"C", "P"}
    assert set(chain["pit"]) == {"seen"}
    assert (chain["period_end"] == NOW).all()
    assert (chain["oi_period_end"] == NOW - 8 * HOUR).all()
    assert set(chain["greeks_source"]) == {"model"}
    assert set(chain["price_unit"]) == {"AAA"}
    assert len(make(now=D0 + 59 * DAY).option_chain("AAA").frame) == 3 * 9 * 2


def test_put_call_parity_holds_in_the_chain(chain):  # with prices in coin: C - P = 1 - K / F
    assert parity_error(chain).max() < 1e-12


def test_the_quotes_are_ordered_and_positive(chain):
    assert (chain["bid"] > 0).all()
    assert (chain["bid"] <= chain["mark"]).all()
    assert (chain["mark"] <= chain["ask"]).all()
    assert (chain["bid_iv"] < chain["mark_iv"]).all()
    assert (chain["mark_iv"] < chain["ask_iv"]).all()
    expiry, strike, _ = terms(chain)
    assert chain.assign(e=expiry, k=strike).groupby(["e", "k"])["mark_iv"].nunique().eq(1).all()
    assert chain["mark_iv"].nunique() > 2  # a smile


def black_76(forward, strike, years, vol, side):
    xp = array_module("cpu")
    total = vol * np.sqrt(years)
    d1 = np.log(forward / strike) / total + total / 2
    call = forward * norm_cdf(d1, xp) - strike * norm_cdf(d1 - total, xp)
    return np.where(side == "C", call, call - forward + strike)


def test_the_greeks_are_those_of_black_76(chain):
    expiry, strike, side = terms(chain)
    forward, vol = chain["forward"].to_numpy(), chain["mark_iv"].to_numpy()
    years = ((expiry - chain["period_end"]) / (365 * DAY)).to_numpy()
    k, side = strike.to_numpy(), side.to_numpy()

    def value(f=forward, t=years, v=vol):
        return black_76(f, k, t, v, side)

    assert value() / forward == pytest.approx(chain["mark"].to_numpy(), abs=1e-12)
    h = forward * 1e-4
    assert (value(f=forward + h) - value(f=forward - h)) / (2 * h) == pytest.approx(chain["delta"], abs=1e-6)
    assert (value(f=forward + h) - 2 * value() + value(f=forward - h)) / h**2 == pytest.approx(chain["gamma"], abs=1e-5)
    assert (value(v=vol + 1e-5) - value(v=vol - 1e-5)) / 2e-5 == pytest.approx(chain["vega"], rel=1e-5, abs=1e-6)
    per_day = (value(t=years - 1e-4) - value(t=years + 1e-4)) / (2e-4 * 365)
    assert per_day == pytest.approx(chain["theta"], rel=1e-3, abs=1e-6)


@pytest.mark.parametrize("now", [D0 - HOUR, D0 + 91 * DAY])
def test_a_snapshot_outside_the_world_is_a_gap(now):
    outside = make(now=now)
    for batch in (outside.option_chain("AAA"), outside.instruments(), outside.status()):
        assert batch.frame.empty
        assert holes(batch) == [(now, now, "empty")]


@pytest.mark.parametrize(
    "ask",
    [
        lambda p: p.option_chain("ZZZ"),
        lambda p: p.trades("ZZZ", D0, D0 + DAY),
        lambda p: p.series("USDX-BRL", D0, D0 + DAY),
    ],
)
def test_an_unknown_asset_or_series_is_not_found(ask, provider):
    with pytest.raises(DataNotFoundError):
        ask(provider)


@pytest.mark.parametrize("wrong", ["synthetic:spot:ZZZUSDX", "binance:spot:AAAUSDX"])
def test_an_unknown_instrument_is_not_found(wrong, provider, aaa):
    venue, _, symbol = wrong.split(":")
    other = InstrumentSpec(**{**vars(aaa), "instrument_id": wrong, "venue": venue, "symbol": symbol})
    for ask in (provider.funding, provider.open_interest, provider.trades):
        with pytest.raises(DataNotFoundError):
            ask(other, D0, D0 + DAY)
    with pytest.raises(DataNotFoundError):
        provider.bars(other, "trade", "1h", D0, D0 + DAY)


def test_two_threads_get_the_same(provider, aaa):
    def ask(_):
        return provider.bars(aaa, "trade", "1h", D0, D0 + 5 * DAY).frame

    with ThreadPoolExecutor(2) as pool:
        first, second = pool.map(ask, range(2))
    assert_frame_equal(first, second)


def test_a_change_of_a_returned_frame_does_not_reach_the_world(provider, aaa):
    first = provider.bars(aaa, "trade", "1h", D0, D0 + DAY).frame
    expected = first.copy()
    first.loc[:, "close"] = 0.0
    assert_frame_equal(provider.bars(aaa, "trade", "1h", D0, D0 + DAY).frame, expected)


@pytest.mark.parametrize(
    "wrong",
    [
        {"seed": -1},
        {"seed": 1.5},
        {"seed": 1, "days": 0},
        {"seed": 1, "start": datetime(2024, 1, 1)},
        {"seed": 1, "start": datetime(2024, 1, 1, 0, 30, tzinfo=UTC)},
    ],
)
def test_a_world_that_cannot_be_is_refused(wrong):
    with pytest.raises(SchemaError):
        World(**wrong)


@pytest.mark.parametrize("days", [1, 30])
def test_a_short_world_has_only_what_happened_in_it(days):
    short = make(days=days, now=D0 + days * DAY)
    ids = set(short.instruments().frame["instrument_id"])
    assert "synthetic:spot:AAAUSDX" in ids
    assert "synthetic:spot:DDDUSDX#2" not in ids
    assert len(short.status().frame) == (3 if days > 10 else 1)


def test_the_license_of_the_repository_is_there():
    assert (Path(__file__).resolve().parents[1] / "LICENSE").is_file()


STORED_CLOSE = 142.82020770869664


def test_an_end_beyond_the_world_leaves_no_silent_hole():
    short = make(days=30, now=D0 + 70 * DAY)
    world_end = D0 + 30 * DAY
    ccc = Specs(make(days=30, now=world_end).instruments().frame).only("synthetic:perp:CCCUSDX")
    batch = short.bars(ccc, "trade", "1h", D0 + 29 * DAY, D0 + 62 * DAY)
    assert len(batch.frame) == 24
    assert holes(batch) == [(world_end, D0 + 62 * DAY, "empty")]


def test_a_chain_of_expired_options_says_so():
    now = D0 + 130 * DAY
    batch = make(days=150, now=now).option_chain("AAA")
    assert batch.frame.empty
    assert holes(batch) == [(now, now, "retired")]


def test_the_mark_of_the_future_carries_the_full_carry(provider, specs):
    future = spec(specs, "future:AAAUSDX-240331")
    mark = provider.bars(future, "mark", "1h", D0, NOW).frame
    index = provider.bars(future, "index", "1h", D0, NOW).frame
    carry = 0.08 * ((D0 + 90 * DAY - mark["period_end"]) / (365 * DAY))
    assert (mark["close"] / index["close"] - 1 - carry).abs().max() < 0.002


# What was known at a time: an early clock must say what a late one says, cut to what was available then.
LATE = D0 + 91 * DAY
CLOCKS = {
    "middle of an hour": D0 + 8 * DAY + HOUR / 2,
    "end of an hour": D0 + 8 * DAY + HOUR * 55 / 60,
    "inside the outage": D0 + 10 * DAY + 6 * HOUR + HOUR / 2,
    "inside a funding interval": D0 + 30 * DAY + 10 * HOUR,
    "before an option expires": D0 + 60 * DAY - HOUR / 2,
    "before the future expires": D0 + 90 * DAY - 3 * HOUR / 2,
}
OF_THE_CALL = ["retrieved_at", "first_seen_at"]


def asks(specs):
    """Every method that takes a window, as ``(name, ask(provider, start, end))``."""
    bbb, ccc = spec(specs, "perp:BBBUSDX"), spec(specs, "perp:CCCUSDX")
    aaa, future = spec(specs, "perp:AAAUSDX"), spec(specs, "future:AAAUSDX-240331")
    option = spec(specs, "option:AAA-240301-100-C")
    for one in (aaa, future, ccc):
        for price_type in ("trade", "mark", "index"):
            yield f"{price_type} bars of {one.symbol}", lambda p, s, e, o=one, t=price_type: p.bars(o, t, "1h", s, e)
    for one in (aaa, bbb, ccc):
        yield f"funding of {one.symbol}", lambda p, s, e, o=one: p.funding(o, s, e)
    for one in (aaa, future):
        yield f"open interest of {one.symbol}", lambda p, s, e, o=one: p.open_interest(o, s, e)
    for one in (aaa, future, option, "AAA"):
        yield f"trades of {getattr(one, 'symbol', one)}", lambda p, s, e, o=one: p.trades(o, s, e)
    yield "series", lambda p, s, e: p.series("USDX-USD", s, e)


@pytest.mark.parametrize("clock", list(CLOCKS))
def test_a_clock_sees_only_what_was_available(clock, specs):
    now = CLOCKS[clock]
    early, late = make(now=now), make(now=LATE)
    for name, ask in asks(specs):
        known = ask(early, D0, LATE).frame.drop(columns=OF_THE_CALL)
        every = ask(late, D0, LATE).frame
        expected = every[every["available_at"] <= now].drop(columns=OF_THE_CALL).reset_index(drop=True)
        assert_frame_equal(known, expected, obj=name)


def spot_bars(provider, specs):
    return provider.bars(spec(specs, "spot:AAAUSDX"), "trade", "1h", D0, LATE).frame


@pytest.mark.parametrize("clock", list(CLOCKS))
def test_the_chain_is_priced_from_the_last_completed_bar(clock, specs):
    now = CLOCKS[clock]
    provider = make(now=now)
    bars = spot_bars(provider, specs)
    if clock == "inside the outage":  # no bar is served for the hour before: the market went on without the venue
        bars = spot_bars(make(now=LATE), specs)
        bars = bars[bars["period_end"] <= D0 + 10 * DAY + 5 * HOUR]
        now = D0 + 10 * DAY + 5 * HOUR + HOUR / 2
        provider = make(now=now)
    assert now - bars["period_end"].iloc[-1] < HOUR
    index = provider.option_chain("AAA").frame["index_price"]
    assert index.tolist() == [bars["close"].iloc[-1]] * len(index)


@pytest.fixture(scope="module")
def option_trades(specs):
    return make(now=LATE).trades("AAA", D0, LATE).frame


def test_an_option_trade_stands_on_the_last_completed_bar(option_trades, specs):
    bars = spot_bars(make(now=LATE), specs)
    last = pd.merge_asof(option_trades.sort_values("period_end"), bars[["period_end", "close"]], on="period_end")
    # The first hour has no bar before it, and after the outage the last hour of it has no bar.
    after_outage = last["period_end"].between(D0 + 10 * DAY + 8 * HOUR, D0 + 10 * DAY + 9 * HOUR, "left")
    last = last[~after_outage & last["close"].notna()]
    assert len(last) > 500
    assert_series_equal(last["index_price"], last["close"], check_names=False)


def test_an_option_trade_is_priced_from_its_iv(option_trades):
    expiry, strike, side = terms(option_trades)
    years = ((expiry - option_trades["period_end"]) / (365 * DAY)).to_numpy()
    forward = option_trades["index_price"].to_numpy() * (1 + 0.08 * years)
    value = black_76(forward, strike.to_numpy(), years, option_trades["iv"].to_numpy(), side.to_numpy())
    assert option_trades["price"].to_numpy() == pytest.approx(np.maximum(value / forward, 1e-16), abs=1e-12)


def joined(gaps):
    """Gaps that touch and say the same are one."""
    found = []
    for gap in gaps:
        same = found and (found[-1][1], found[-1][2], found[-1][3]) == (gap.start, gap.reason, gap.detail)
        if same:
            found[-1] = (found[-1][0], gap.end, gap.reason, gap.detail)
        else:
            found.append((gap.start, gap.end, gap.reason, gap.detail))
    return found


@pytest.mark.parametrize(
    "cut",
    [D0, D0 + 10 * DAY + 6 * HOUR + HOUR / 2, D0 + 30 * DAY + HOUR / 2, D0 + 60 * DAY, D0 + 81 * DAY - HOUR],
    ids=["at the listing", "in the outage", "in an interval", "at an end", "before the clock"],
)
def test_two_halves_have_the_rows_and_gaps_of_the_whole(cut, provider, specs):
    start, end = D0 - DAY, D0 + 91 * DAY
    for name, ask in asks(specs):
        whole = ask(provider, start, end)
        first, second = ask(provider, start, cut), ask(provider, cut, end)
        rows = [batch.frame for batch in (first, second) if len(batch.frame)]
        halves = pd.concat(rows, ignore_index=True) if rows else whole.frame.iloc[:0]
        keys = ["instrument_id" if "instrument_id" in halves else "series_id", "period_end"]
        keys += ["venue_trade_id"] if "venue_trade_id" in halves else []
        assert_frame_equal(
            halves.sort_values(keys, ignore_index=True), whole.frame.sort_values(keys, ignore_index=True), obj=name
        )
        assert joined((*first.gaps, *second.gaps)) == joined(whole.gaps), name
