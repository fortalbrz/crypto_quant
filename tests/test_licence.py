"""Licences of data sources, and values that remember their sources. The sources are invented."""

from __future__ import annotations

import array
import functools
import threading
import time
from collections import UserList, deque
from collections.abc import Callable
from dataclasses import FrozenInstanceError
from datetime import UTC, date, datetime
from enum import Enum
from typing import Any

import numpy as np
import pandas as pd
import pyarrow as pa
import pytest

from crypto_quant.errors import CryptoQuantError, DataArgumentError, SchemaError
from crypto_quant.licence import Licence, Sourced, derive, from_frame, output_class
from crypto_quant.models import Batch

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
    frame.attrs = {"note": "mine"}
    before = frame.copy()
    result = from_frame(frame)
    assert result.sources == {"open:a", "chart:a"}
    assert result.value is not frame
    pd.testing.assert_frame_equal(result.value, before)
    pd.testing.assert_frame_equal(frame, before)
    assert frame.attrs == {"note": "mine"}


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


def test_a_million_rows_are_read_without_a_loop_over_them():
    frame = pd.DataFrame({"source": pd.Series(["open:a", "chart:a"] * 500_000, dtype="str")})
    values = frame["source"].tolist()
    start = time.perf_counter()
    assert all(isinstance(value, str) and value.strip() for value in values)
    loop = time.perf_counter() - start  # what one Python step per row costs on this machine
    times = []
    for _ in range(3):
        start = time.perf_counter()
        assert from_frame(frame).sources == {"open:a", "chart:a"}
        times.append(time.perf_counter() - start)
    assert min(times) < loop / 2
    assert frame.attrs == {}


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


def _new_column(a: Any, b: Any) -> Any:
    a["b"] = b
    return a


def _loc(a: Any, b: Any) -> Any:
    a.loc[0, "a"] = b
    return a


def _array(a: Any, b: Any) -> Any:
    a["a"].array[0] = b  # a shallow copy lets this through
    return a


def _attrs(a: Any, b: Any) -> Any:
    a.attrs["seen"].append(b)
    return a


def _series(a: Any, b: Any) -> Any:
    a.array[0] = b
    a += b
    return a


def _add(a: Any, b: Any) -> Any:
    a += b
    np.add(a, b, out=a)
    return a


def _nested(a: Any, b: Any) -> Any:
    a["data"].append(b)
    return a


def _cell(a: Any, b: Any) -> Any:
    a["a"].iloc[0].append(b)
    return a


def _item(a: Any, b: Any) -> Any:
    a[0].append(b)
    return a


def _frame_with_attrs() -> pd.DataFrame:
    frame = OPEN.copy()
    frame.attrs = {"seen": []}
    return frame


def _objects() -> np.ndarray:
    return np.array([[1.0], [2.0, 3.0]], dtype=object)


@pytest.mark.parametrize(
    ("make", "change"),
    [
        (OPEN.copy, _new_column),
        (OPEN.copy, _loc),
        (OPEN.copy, _array),
        (_frame_with_attrs, _attrs),
        (OPEN.a.copy, _series),
        (lambda: OPEN.a.astype("Float64"), _series),
        (lambda: np.array([1.0, 2.0]), _add),
        (lambda: {"data": [1.0]}, _nested),
        (lambda: pd.DataFrame({"a": pd.Series([[1.0]], dtype=object)}), _cell),
        (lambda: pd.Series([[1.0]], dtype=object), _item),
        (_objects, _item),
        (lambda: {"data": np.array([1.0])}, lambda a, b: a["data"].fill(b)),
    ],
    ids=[
        "new column",
        "loc",
        "column array",
        "attrs",
        "series",
        "extension series",
        "array",
        "nested dict",
        "cell of a frame",
        "cell of a series",
        "cell of an array",
        "array in a dict",
    ],
)
def test_what_a_function_changes_in_place_does_not_reach_an_input(make, change):
    given = Sourced(make(), frozenset({"open:a"}))
    result = derive(change, given, Sourced(7.0, frozenset({"private:a"})))
    np.testing.assert_equal(_plain(given.value), _plain(make()))
    assert result.sources == {"open:a", "private:a"}


def _plain(value: Any) -> Any:
    """Columns, cells and attributes as lists and dicts, which ``assert_equal`` compares to the end."""
    if isinstance(value, pd.DataFrame):
        return {"attrs": value.attrs, **{name: list(column) for name, column in value.items()}}
    return list(value) if isinstance(value, (pd.Series, np.ndarray)) else value


def test_a_figure_that_a_function_draws_on_stays_as_it_was():
    graph_objects = pytest.importorskip("plotly.graph_objects")
    given = Sourced(graph_objects.Figure(), frozenset({"open:a"}))
    result = derive(lambda figure, y: figure.add_scatter(y=y), given, Sourced([1.0], frozenset({"private:a"})))
    assert len(given.value.data) == 0
    assert len(result.value.data) == 1


def test_a_cupy_array_is_copied_as_cupy_does_it():
    class Device:
        shape = (1,)

        def __init__(self) -> None:
            self.values = [1]

        def copy(self) -> Device:
            return Device()

    Device.__module__ = "cupy"
    given = Sourced(Device(), frozenset({"open:a"}))
    derive(lambda a: a.values.append(2), given)
    assert given.value.values == [1]


def test_an_input_that_cannot_be_copied_is_refused_before_the_call():
    calls = []
    with pytest.raises(DataArgumentError, match=r"cannot be copied.*in place"):
        derive(lambda a: calls.append(1), Sourced(threading.Lock(), frozenset({"open:a"})))
    assert calls == []


def test_an_input_that_is_no_sourced_value_is_not_copied():
    lock = threading.Lock()
    assert derive(lambda a: a, lock).value is lock


def test_what_the_caller_changes_after_from_frame_does_not_reach_it():
    frame = OPEN.copy()
    held = from_frame(frame)
    frame["b"] = PRIVATE.b
    frame.loc[0, "a"] = 9.0
    pd.testing.assert_frame_equal(held.value, OPEN)


def test_from_frame_holds_its_own_cells():
    frame = pd.DataFrame({"a": pd.Series([[1.0]], dtype=object), "source": ["open:a"]})
    held = from_frame(frame)
    frame["a"].iloc[0].append(2.0)
    assert held.value["a"].iloc[0] == [1.0]


@pytest.mark.parametrize(
    "value",
    [
        [Sourced(1, frozenset())],
        (1, [Sourced(1, frozenset())]),
        {Sourced(1, frozenset())},
        {"a": Sourced(1, frozenset())},
        {Sourced(1, frozenset()): 1},
        deque([Sourced(1, frozenset())]),
        [_LOOP, Sourced(1, frozenset())],
    ],
)
def test_a_value_that_holds_a_sourced_value_is_refused(value):
    with pytest.raises(SchemaError, match="Sourced"):
        Sourced(value, frozenset({"open:a"}))
    with pytest.raises(SchemaError, match="Sourced"):
        derive(lambda a: value, Sourced(1, frozenset({"open:a"})))


@pytest.mark.parametrize("value", [_LOOP, [OPEN], range(10**15), [range(10**15)], memoryview(b"a"), "text"])
def test_a_value_without_a_sourced_value_is_held(value):
    assert Sourced(value, frozenset()).value is value


def _fastest(run: Callable[[], object]) -> float:
    """Seconds of the fastest of three runs."""
    times = []
    for _ in range(3):
        start = time.perf_counter()
        run()
        times.append(time.perf_counter() - start)
    return min(times)


def test_a_long_list_of_numbers_is_held_quickly():
    values = [1.0] * 1_000_000
    loop = _fastest(lambda: all(isinstance(value, float) for value in values))  # one Python step per number
    assert _fastest(lambda: Sourced(values, frozenset())) < loop


def _join(*args: Any, **kwargs: Any) -> None:
    raise AssertionError("never called")


@pytest.mark.parametrize(
    "function",
    [
        OPEN.merge,
        OPEN.a.to_numpy().sum,
        [OPEN].count,
        functools.partial(_join, OPEN),
        functools.partial(_join, other=OPEN),
        functools.partial(OPEN.merge),
        functools.partial(_join, functools.partial(_join, [OPEN])),
        functools.partial(_join, key=OPEN.a.sum),
        functools.partial(functools.partial(_join, OPEN), 1),
    ],
)
def test_data_bound_to_the_function_is_refused(function: Callable[..., Any]):
    with pytest.raises(DataArgumentError, match=r"function.*as an input"):
        derive(function, Sourced(1, frozenset({"open:a"})))


@pytest.mark.parametrize(
    ("function", "value"),
    [
        (max, [1]),
        (", ".join, ["a"]),
        (np.add.reduce, [1]),
        (functools.partial(max, key=abs), [1]),
        ([1].count, 1),
        (dict.fromkeys, [1]),
    ],
)
def test_a_function_that_binds_no_data_is_called(function, value):
    assert derive(function, Sourced(value, frozenset({"open:a"}))).sources == {"open:a"}


@pytest.mark.parametrize(
    "data",
    [deque([OPEN]), UserList([OPEN]), memoryview(b"a"), array.array("d", [1.0]), [array.array("d")]],
    ids=["deque", "UserList", "memoryview", "array", "array in a list"],
)
def test_more_data_as_an_option_is_refused(data):
    with pytest.raises(DataArgumentError, match="'other'"):
        derive(lambda a, other: a, Sourced(1, frozenset({"open:a"})), other=data)


def test_a_long_range_is_a_setting():
    assert derive(lambda a, other: a, Sourced(1, frozenset({"open:a"})), other=range(10**15)).value == 1


@pytest.mark.parametrize("given", [Batch(OPEN, (), ()), Sourced(1, frozenset()), None, OPEN.a])
def test_from_frame_says_what_it_takes(given):
    with pytest.raises(SchemaError, match="DataFrame"):
        from_frame(given)


@pytest.mark.parametrize("given", [Sourced(1, frozenset({"open:a"})), "open:a", None, ["open:a"]])
def test_output_class_says_what_it_takes(given):
    with pytest.raises(SchemaError, match="set of sources"):
        output_class(given, LICENCES)


def test_output_class_says_that_it_takes_a_mapping_of_licences():
    licence: Any = LICENCES["open:a"]
    with pytest.raises(SchemaError, match="licence of each source"):
        output_class(frozenset({"open:a"}), licence)


class _Name(str, Enum):  # ruff: ignore[manual-str-enum]  # StrEnum would hide a str(name)
    PRIVATE = "private:a"


def test_a_source_keeps_its_text():
    frame = pd.DataFrame({"source": pd.Series([_Name.PRIVATE], dtype=object)})
    for sources in (from_frame(frame).sources, Sourced(1, frozenset({_Name.PRIVATE})).sources):
        assert [(type(source), source) for source in sources] == [(str, "private:a")]


def test_several_frames_are_given_one_by_one():
    result = derive(lambda *frames: pd.concat(frames), from_frame(OPEN), from_frame(PRIVATE))
    assert result.sources == {"open:a", "private:a"}
