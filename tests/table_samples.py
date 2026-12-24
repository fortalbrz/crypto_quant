"""Invented rows of the tables: one filled row per table, and the bars that several tests use."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pandas as pd

from crypto_quant.models import TABLES

T0 = datetime(2026, 1, 1, tzinfo=UTC)
HOUR = timedelta(hours=1)
ID = "binance:perp:AAAUSDT"

_COMMON = {
    "venue": "binance",
    "instrument_id": ID,
    "source": "binance:archive",
    "available_at": T0 + HOUR,
    "first_seen_at": T0 + 2 * HOUR,
    "retrieved_at": T0 + 2 * HOUR,
    "pit": "rule",
}

_OWN = {
    "instruments": {
        "symbol": "AAAUSDT",
        "kind": "perp",
        "asset_id": "aaa",
        "asset_class": "crypto",
        "base": "AAA",
        "quote": "USDT",
        "settle": "USDT",
        "inverse": False,
        "multiplier": "1",
        "qty_unit": "base",
        "qty_step": "0.001",
        "min_qty": "0.001",
        "min_notional": "5",
        "price_rule": '{"size":"0.01"}',
        "calendar": "24x7",
        "expiry": T0 + 90 * 24 * HOUR,
        "strike": "100",
        "option_type": "C",
        "funding_schedule": '{"interval_h":8}',
        "fee_schedule": '{"maker":"0.0002","taker":"0.0005"}',
        "maintenance_tiers": "[]",
        "valid_from": T0,
        "valid_to": T0 + 24 * HOUR,
        "valid_from_basis": "venue",
    },
    "bars": {
        "price_type": "trade",
        "interval": "1h",
        "period_start": T0,
        "period_end": T0 + HOUR,
        "open": 100.0,
        "high": 102.0,
        "low": 99.0,
        "close": 101.0,
        "volume_base": 3.5,
        "volume_quote": 351.0,
        "trades": 7,
        "taker_buy_base": 1.5,
        "is_final": True,
    },
    "funding": {
        "kind": "realised",
        "period_end": T0 + 8 * HOUR,
        "ts_raw": T0 + 8 * HOUR + timedelta(microseconds=1000),
        "rate": 0.0001,
        "interval_h": 8,
        "ref_price": 100.5,
        "ref_kind": "mark",
    },
    "open_interest": {
        "period_end": T0,
        "oi_base": 12.0,
        "oi_quote": 1200.0,
        "raw_value": 24.0,
        "raw_unit": "base",
        "sides_raw": 2,
    },
    "option_quotes": {
        "period_end": T0,
        "bid": 0.01,
        "ask": 0.02,
        "mark": 0.015,
        "price_unit": "AAA",
        "bid_iv": 0.5,
        "ask_iv": 0.6,
        "mark_iv": 0.55,
        "forward": 101.0,
        "index_price": 100.0,
        "oi_base": 4.0,
        "oi_period_end": T0 - 8 * HOUR,
        "delta": 0.4,
        "gamma": 0.01,
        "vega": 0.2,
        "theta": -0.1,
        "greeks_source": "venue",
    },
    "trades": {
        "venue_trade_id": "1001",
        "ts_raw": T0,
        "period_end": T0,
        "price": 100.0,
        "price_unit": "USDT",
        "qty_base": 0.5,
        "raw_qty": 0.5,
        "raw_unit": "base",
        "side": "buy",
        "iv": 0.5,
        "mark": 100.1,
        "index_price": 100.2,
        "is_block": False,
        "is_liquidation": False,
    },
    "series": {"series_id": "AAA_SUPPLY", "period_end": T0, "period_start": T0, "value": 21.0, "unit": "AAA"},
    "asset_daily": {
        "asset_id": "aaa",
        "period_end": T0,
        "price_usd": 100.0,
        "cap_usd": 2100.0,
        "cap_kind": "circulating",
        "supply": 21.0,
        "volume_usd": 500.0,
    },
    "venue_status": {"period_end": T0, "item": "system", "state": "ok", "detail": "none"},
    "book_snapshots": {
        "period_end": T0,
        "side": "bid",
        "level": 0,
        "sequence": 2**60 + 1,
        "price": 100.0,
        "size_base": 2.0,
    },
    "downloads": {
        "url": "https://example.invalid/AAA.zip",
        "retrieved_at": T0,
        "bytes": 1024,
        "sha256": "0" * 64,
        "terms_version": "2026-01-01",
        "rows": 24,
    },
    "coverage": {
        "item": "bars",
        "venue": "binance",
        "scope": ID,
        "start": T0,
        "end": T0 + 24 * HOUR,
        "retrieved_at": T0 + 25 * HOUR,
        "state": "done",
        "reason": "empty",
        "detail": "none",
        "rows": 24,
        "bytes": 1024,
    },
}


def filled_row(table: str) -> pd.DataFrame:
    """One row of a table with a value in every column, with the types that ``conform`` gives."""
    schema = TABLES[table]
    values = _COMMON | _OWN[table]
    row = pd.DataFrame([{name: values[name] for name in schema.columns}])
    return row.astype({name: _dtype(schema.columns[name]) for name in schema.columns})


def _dtype(kind: object) -> str:
    return {
        "timestamp[us, tz=UTC]": "datetime64[us, UTC]",
        "double": "float64",
        "int64": "Int64",
        "bool": "boolean",
        "string": "str",
    }[str(kind)]


def sample_bars() -> pd.DataFrame:
    """Hourly bars of two invented instruments on 2026-01-31 and 2026-02-01, not sorted."""
    starts = [datetime(2026, 2, 1, tzinfo=UTC), datetime(2026, 1, 31, 23, tzinfo=UTC)]
    rows = [
        filled_row("bars").assign(instrument_id=f"binance:perp:{symbol}", period_start=start, period_end=start + HOUR)
        for symbol in ("BBBUSDT", "AAAUSDT")
        for start in starts
    ]
    return pd.concat(rows, ignore_index=True)
