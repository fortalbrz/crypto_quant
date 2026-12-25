"""The table ``[http]``: what it may hold, what the shipped profile says, and that nothing else holds a default."""

from __future__ import annotations

import re
import tomllib
from dataclasses import asdict, fields

import pytest

from crypto_quant.config.loader import ConfigInvalidError, load_settings, profile_text
from crypto_quant.config.schema import SCHEMA
from crypto_quant.providers.base import HttpLimits

VALUES = {
    "requests_per_second": 5,
    "connect_timeout_s": 5,
    "read_timeout_s": 60,
    "request_max_s": 300,
    "max_body_mb": 256,
    "retries": 3,
    "backoff_s": 1,
    "rate_limit_wait_s": 10,
    "rate_limit_tries": 5,
    "max_wait_s": 120,
    "max_hold_s": 86400,
    "clock_warn_s": 60,
}


def with_values(folder, **values):
    """A file with the shipped values but these, and the line of the first of them."""
    text = profile_text()
    for name, value in values.items():
        text, count = re.subn(rf"^{name} = \S+", f"{name} = {value}", text, flags=re.MULTILINE)
        assert count == 1
    path = folder / "config.toml"
    path.write_text(text, encoding="utf-8")
    first = next(iter(values))
    return path, next(n for n, line in enumerate(text.splitlines(), 1) if line.startswith(f"{first} = "))


def test_the_shipped_values():
    assert tomllib.loads(profile_text())["http"] == VALUES


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("requests_per_second", 0.09), ("requests_per_second", 20.1),
        ("connect_timeout_s", 0.9), ("connect_timeout_s", 61),
        ("read_timeout_s", 0.9), ("read_timeout_s", 300.5),
        ("request_max_s", 3601),
        ("max_body_mb", 0), ("max_body_mb", 2049), ("max_body_mb", 1.5),
        ("retries", -1), ("retries", 11),
        ("backoff_s", 0.09), ("backoff_s", 61),
        ("rate_limit_wait_s", 0.9), ("rate_limit_wait_s", 601),
        ("rate_limit_tries", 0), ("rate_limit_tries", 11),
        ("max_wait_s", 0.9), ("max_wait_s", 3601),
        ("max_hold_s", 604801),
        ("clock_warn_s", 0.9), ("clock_warn_s", 3601),
    ],
)  # fmt: skip
def test_a_value_outside_its_bounds_is_refused(name, value, tmp_path):
    path, line = with_values(tmp_path, **{name: value})
    with pytest.raises(ConfigInvalidError, match=rf"line {line}: http\.{name} ") as found:
        load_settings(path)
    assert str(path) in str(found.value)
    assert [(issue.path, issue.line) for issue in found.value.issues] == [(f"http.{name}", line)]


@pytest.mark.parametrize(
    "values",
    [
        {"requests_per_second": 0.1, "connect_timeout_s": 1, "read_timeout_s": 1, "request_max_s": 1.1, "retries": 0},
        {"max_body_mb": 1, "backoff_s": 0.1, "rate_limit_wait_s": 1, "rate_limit_tries": 1, "max_wait_s": 1, "max_hold_s": 1, "clock_warn_s": 1},
        {"requests_per_second": 20, "connect_timeout_s": 60, "read_timeout_s": 300, "request_max_s": 3600, "retries": 10},
        {"max_body_mb": 2048, "backoff_s": 60, "rate_limit_wait_s": 600, "rate_limit_tries": 10, "max_wait_s": 3600, "max_hold_s": 604800, "clock_warn_s": 3600},
    ],
)  # fmt: skip
def test_the_bounds_themselves_are_allowed(values, tmp_path):
    path, _ = with_values(tmp_path, **values)
    assert {name: load_settings(path).table("http")[name] for name in values} == values


@pytest.mark.parametrize(
    ("values", "other"),
    [
        ({"request_max_s": 60}, "read_timeout_s"),
        ({"request_max_s": 0}, "read_timeout_s"),
        ({"rate_limit_wait_s": 121}, "max_wait_s"),
        ({"max_hold_s": 119}, "max_wait_s"),
        ({"max_hold_s": -1}, "max_wait_s"),
    ],
)
def test_two_values_that_do_not_fit_name_both_keys(values, other, tmp_path):
    path, line = with_values(tmp_path, **values)
    (name,) = values
    with pytest.raises(ConfigInvalidError, match=rf"line {line}: http\.{name} must .*http\.{other}") as found:
        load_settings(path)
    assert [(issue.code, issue.path) for issue in found.value.issues] == [("bad_value", f"http.{name}")]


def test_no_limit_has_a_default():
    with pytest.raises(TypeError, match=f"{len(VALUES)} required"):
        HttpLimits()  # pyrefly: ignore[missing-argument]
    assert [field.name for field in fields(HttpLimits)] == list(SCHEMA.tables["http"])


def test_the_limits_are_those_of_the_table():
    limits = HttpLimits.of({**VALUES, "retries": 7})
    assert asdict(limits) == {**VALUES, "retries": 7}
