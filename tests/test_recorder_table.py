"""The table ``[recorder]``: what it may hold and what the shipped profile says."""

from __future__ import annotations

import re
import tomllib

import pytest

from crypto_quant.config.doctor import repair
from crypto_quant.config.loader import ConfigInvalidError, load_settings, profile_text
from crypto_quant.config.schema import SCHEMA

VALUES = {
    "option_assets": ["BTC", "ETH"],
    "option_settlements": ["coin", "usdc"],
    "min_free_gb": 5,
    "estimate_days": 7,
    "max_failed_days": 3,
}


def with_value(folder, name, value):
    text, count = re.subn(rf"^{name} = [^#\n]+", f"{name} = {value} ", profile_text(), flags=re.MULTILINE)
    assert count == 1
    path = folder / "config.toml"
    path.write_text(text, encoding="utf-8")
    return path


def test_the_shipped_values():
    assert tomllib.loads(profile_text())["recorder"] == VALUES
    assert list(SCHEMA.tables["recorder"]) == list(VALUES)


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("option_assets", "[]"), ("option_assets", '["BTC", "BTC"]'), ("option_assets", '["SOL"]'),
        ("option_assets", '["btc"]'), ("option_assets", '"BTC"'), ("option_assets", "5"), ("option_assets", '[["BTC"]]'),
        ("option_settlements", "[]"), ("option_settlements", '["usdc", "coin", "usdc"]'),
        ("option_settlements", '["USDC"]'), ("option_settlements", '["usdt"]'),
        ("min_free_gb", -0.1), ("min_free_gb", '"5"'), ("min_free_gb", "inf"),
        ("estimate_days", 0), ("estimate_days", 1.5),
        ("max_failed_days", 0), ("max_failed_days", 2.0),
    ],
)  # fmt: skip
def test_a_value_that_is_not_allowed_names_its_key(name, value, tmp_path):
    path = with_value(tmp_path, name, value)
    with pytest.raises(ConfigInvalidError, match=rf"recorder\.{name} ") as found:
        load_settings(path)
    (issue,) = found.value.issues
    assert issue.path == f"recorder.{name}"
    assert issue.line is not None
    assert path.read_text(encoding="utf-8").splitlines()[issue.line - 1].startswith(name)


def test_doctor_adds_the_table_to_an_older_file():
    text = profile_text()
    start, end = text.index("[recorder]"), text.index("[providers.binance]")
    found = repair(text[:start] + text[end:], SCHEMA, text)
    assert found.left == ()
    assert tomllib.loads(found.text)["recorder"] == VALUES


@pytest.mark.parametrize(
    ("name", "value", "read"),
    [
        ("option_assets", '["ETH"]', ("ETH",)),
        ("option_settlements", '["usdc"]', ("usdc",)),
        ("min_free_gb", 0, 0),
        ("min_free_gb", 0.5, 0.5),
        ("estimate_days", 1, 1),
        ("max_failed_days", 1, 1),
    ],
)
def test_the_bounds_themselves_are_allowed(name, value, read, tmp_path):
    assert load_settings(with_value(tmp_path, name, value)).table("recorder")[name] == read
