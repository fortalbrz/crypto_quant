"""Licences of data sources, and values that remember their sources. The sources are invented."""

from __future__ import annotations

import time
from dataclasses import FrozenInstanceError
from datetime import UTC, date, datetime
from typing import Any

import numpy as np
import pandas as pd
import pyarrow as pa
import pytest

from crypto_quant.errors import CryptoQuantError, DataArgumentError, SchemaError
from crypto_quant.licence import Licence, Sourced, derive, from_frame, output_class

PERMISSIONS = (
    "redistribute",
    "publish_charts",
    "allow_ml",
    "allow_index",
    "commercial",
    "share_models",
    "automated",
)
RECORD: dict[str, Any] = {"storage": "local", "terms_url": "https://example.org", "read_on": date(2026, 12, 24)}
LICENCES = {
    "open:a": Licence(**RECORD, redistribute=True, publish_charts=True),
    "chart:a": Licence(**RECORD, publish_charts=True),
    "private:a": Licence(**RECORD),
    "shared:a": Licence(**RECORD, redistribute=True),
    "none:a": Licence(**(RECORD | {"storage": "none"}), redistribute=True, publish_charts=True),
}
OPEN = pd.DataFrame({"t": [1, 2], "a": [1.0, 2.0], "source": ["open:a", "open:a"]})
PRIVATE = pd.DataFrame({"t": [1, 2], "b": [3.0, 4.0], "source": ["private:a", "private:a"]})


class _Cupy:
    """Stands for a CuPy array, which a machine without a card cannot make."""

    shape = (1,)


_Cupy.__module__ = "cupy"


def test_permissions_default_to_no():
    minimal = Licence(**RECORD)
    assert [getattr(minimal, name) for name in PERMISSIONS] == [False] * len(PERMISSIONS)
    assert minimal.retention == "unknown"


@pytest.mark.parametrize("name", ["storage", "terms_url", "read_on"])
def test_a_licence_needs_its_record(name):
    with pytest.raises(TypeError, match=name):
        Licence(**{key: value for key, value in RECORD.items() if key != name})


@pytest.mark.parametrize("name", PERMISSIONS)
@pytest.mark.parametrize("value", ["no", "", 0, 1, None, np.True_])
def test_only_a_bool_is_a_permission(name, value):
    with pytest.raises(SchemaError, match=name):
        Licence(**RECORD, **{name: value})


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("storage", "cloud"),
        ("storage", None),
        ("storage", pd.NA),
        ("storage", np.array(["local", "none"])),
        ("retention", pd.NA),
        ("retention", np.array(["unknown", "perpetual"])),
        ("retention", "forever"),
        ("retention", ""),
        ("terms_url", ""),
        ("terms_url", "  "),
        ("terms_url", None),
        ("read_on", "2026-12-24"),
        ("read_on", datetime(2026, 12, 24, tzinfo=UTC)),
        ("read_on", pd.NaT),
        ("read_on", None),
    ],
)
def test_a_wrong_record_is_refused_when_made(name, value):
    with pytest.raises(SchemaError, match=name):
        Licence(**(RECORD | {name: value}))


def test_a_licence_and_a_sourced_value_cannot_change():
    for held, name in ((Licence(**RECORD), "redistribute"), (Sourced(1, frozenset()), "sources")):
        with pytest.raises(FrozenInstanceError):
            setattr(held, name, True)


def test_sources_are_held_as_a_frozenset():
    sources: Any = {"open:a"}
    held = Sourced(1, sources)
    sources.clear()
    assert held.sources == frozenset({"open:a"})
    assert type(held.sources) is frozenset


@pytest.mark.parametrize("sources", ["open:a", b"open:a", ["open:a"], None, {""}, {" "}, {None}, {1}])
def test_sources_that_are_no_set_of_texts_are_refused(sources):
    with pytest.raises(SchemaError, match="sources"):
        Sourced(1, sources)


def test_a_sourced_value_is_never_nested():
    with pytest.raises(SchemaError, match="Sourced"):
        Sourced(Sourced(1, frozenset()), frozenset({"open:a"}))


@pytest.mark.parametrize(
    ("sources", "expected"),
    [
        ({"open:a"}, "open"),
        ({"open:a", "chart:a"}, "chart-only"),
        ({"chart:a"}, "chart-only"),
        ({"open:a", "chart:a", "private:a"}, "local"),
        ({"open:a", "shared:a"}, "local"),
        ({"open:a", "none:a"}, "local"),
        ({"open:a", "nobody:knows"}, "local"),
        (set(), "local"),
    ],
)
def test_the_strictest_source_wins_and_the_unknown_is_private(sources, expected):
    assert output_class(frozenset(sources), LICENCES) == expected


def test_what_is_no_licence_counts_as_none():
    licences: Any = {"open:a": {"redistribute": True}}
    assert output_class(frozenset({"open:a"}), licences) == "local"


@pytest.mark.parametrize("dtype", ["str", "object", "category"])
def test_the_sources_of_a_frame_are_the_values_of_its_column(dtype):
    frame = pd.DataFrame({"source": pd.Series(["open:a", "chart:a", "open:a"], dtype=dtype)})
    before = frame.copy()
    result = from_frame(frame)
    assert result.sources == {"open:a", "chart:a"}
    assert result.value is frame
    pd.testing.assert_frame_equal(frame, before)


@pytest.mark.parametrize("dtype", ["str", "object", "category"])
@pytest.mark.parametrize("missing", [None, np.nan, pd.NA, "", "  "])
def test_a_frame_with_a_missing_source_is_private(dtype, missing):
    frame = pd.DataFrame({"source": pd.Series(["open:a", missing], dtype=dtype)})
    assert from_frame(frame).sources == frozenset()


@pytest.mark.parametrize(
    "frame",
    [
        OPEN.drop(columns="source"),
        OPEN.iloc[:0],
        OPEN.assign(source=["open:a", 7]),
        pd.DataFrame({"source": ["open:a", ["open:a"]]}),
        OPEN[["source", "source"]],
    ],
    ids=["no column", "no row", "no text", "unhashable", "column twice"],
)
def test_a_frame_that_does_not_name_its_sources_is_private(frame):
    assert from_frame(frame).sources == frozenset()


def test_a_million_rows_are_read():
    frame = pd.DataFrame({"source": pd.Series(["open:a", "chart:a"] * 500_000, dtype="str")})
    start = time.perf_counter()
    assert from_frame(frame).sources == {"open:a", "chart:a"}
    assert time.perf_counter() - start < 5.0  # seconds; loose, for a slow machine


def test_derive_joins_the_sources():
    joined = derive(pd.merge, from_frame(OPEN), from_frame(PRIVATE), on="t")
    assert joined.sources == {"open:a", "private:a"}
    assert list(joined.value["b"]) == [3.0, 4.0]


@pytest.mark.parametrize(
    "mix",  # each keeps the column `source` of the open frame
    [lambda a, b: a.assign(b=b.b), lambda a, b: a.merge(b[["t", "b"]], on="t"), lambda a, b: a.assign(a=a.a * b.b)],
)
def test_private_values_inside_an_open_frame_stay_private(mix):
    assert derive(mix, from_frame(OPEN), from_frame(PRIVATE)).sources == {"open:a", "private:a"}


def test_a_plain_input_has_no_sources_and_poisons_the_result():
    result = derive(lambda a, b: b, from_frame(OPEN), OPEN)
    assert result.value is OPEN
    assert output_class(result.sources, LICENCES) == "local"


def test_an_input_without_sources_poisons_the_result():
    unknown = Sourced(2, frozenset())
    assert derive(max, Sourced(1, frozenset({"open:a"})), unknown).sources == frozenset()


def test_without_inputs_the_sources_are_unknown():
    assert derive(lambda: 1).sources == frozenset()
    assert derive(lambda: Sourced(1, frozenset({"open:a"}))) == Sourced(1, frozenset())


@pytest.mark.parametrize(
    ("given", "returned", "expected"),
    [
        ({"open:a"}, {"private:a"}, {"open:a", "private:a"}),
        ({"open:a"}, set(), set()),
        (set(), {"private:a"}, set()),
    ],
)
def test_a_function_that_returns_a_sourced_value_keeps_its_sources(given, returned, expected):
    result = derive(lambda a: Sourced(a + 1, frozenset(returned)), Sourced(1, frozenset(given)))
    assert result == Sourced(2, frozenset(expected))


def test_an_option_that_is_no_data_passes():
    options = {
        "function": "f",
        "on": ["t"],
        "at": pd.Timestamp("2026-12-24", tz="UTC"),
        "rate": np.float64(1.5),
        "arrow": pa.scalar(1),
        "nested": {"a": ({1}, frozenset({"b"}))},
    }
    result = derive(lambda a, **kwargs: kwargs, Sourced(1, frozenset({"open:a"})), **options)
    assert result.value == options


_LOOP: list[object] = []
_LOOP.append(_LOOP)


@pytest.mark.parametrize(
    "data",
    [
        OPEN,
        OPEN.a,
        OPEN.index,
        pd.array([1]),
        pd.Categorical(["a"]),
        np.array([1.0]),
        np.ma.masked_array([1.0]),
        pa.array([1]),
        pa.chunked_array([[1]]),
        pa.table({"a": [1]}),
        pa.record_batch({"a": [1]}),
        _Cupy(),
        Sourced(1, frozenset({"private:a"})),
        [OPEN],
        (1, [np.array([1.0])]),
        {OPEN.a.name: OPEN.a},
        {Sourced(1, frozenset())},
        frozenset({Sourced(1, frozenset())}),
        {Sourced(1, frozenset()): 1},
        {"a": OPEN.a}.values(),
        [_LOOP, OPEN],
    ],
)
def test_data_as_an_option_is_refused_before_the_call(data):
    calls = []
    with pytest.raises(DataArgumentError, match=r"'other'.*as an input") as raised:
        derive(lambda *a, **k: calls.append(1), Sourced(1, frozenset({"open:a"})), other=data)
    assert isinstance(raised.value, TypeError)
    assert isinstance(raised.value, CryptoQuantError)
    assert calls == []


def test_an_option_that_holds_itself_passes():
    assert derive(lambda **k: 1, other=_LOOP).value == 1


@pytest.mark.parametrize("error", [ValueError("boom"), TypeError("boom")])
def test_an_error_of_the_function_passes_through(error):
    def fail(a):
        raise error

    with pytest.raises(type(error)) as raised:
        derive(fail, Sourced(1, frozenset({"open:a"})))
    assert raised.value is error
