"""Licences of data sources, and values that remember which sources they came from (design 7.1 and 15.1).

The repository is public, so the unknown counts as private: a permission that nobody gave is ``False``, and an empty
set of sources means "unknown", which is never published. A source is named by provider and endpoint family, such as
"binance:rest".
"""

from __future__ import annotations

import array
import copy
import functools
from collections.abc import Callable, Mapping, Sequence, Set as AbstractSet, ValuesView
from dataclasses import dataclass, fields
from datetime import date, datetime
from typing import Any, Literal, get_args

import numpy as np
import pandas as pd
import pyarrow as pa

from crypto_quant.errors import DataArgumentError, SchemaError

__all__ = [
    "Licence",
    "OutputClass",
    "Sourced",
    "derive",
    "from_frame",
    "output_class",
]

_Storage = Literal["allowed", "local", "none"]
_Retention = Literal["perpetual", "while_account_open", "delete_on_cancel", "unknown"]
OutputClass = Literal["open", "chart-only", "local"]

_DATA = (np.ndarray, pd.DataFrame, pd.Series, pd.Index, pd.api.extensions.ExtensionArray)
_ARROW = (pa.Array, pa.ChunkedArray, pa.Table, pa.RecordBatch, pa.Tensor)
_BUFFERS = (memoryview, array.array)  # sequences, but of data
_CONTAINERS = (Mapping, Sequence, AbstractSet, ValuesView)  # a deque is a Sequence
# Never searched: text, bytes and buffers hold no objects, and a range only integers, however long it is.
_OPAQUE = (str, bytes, bytearray, range, *_BUFFERS)
# What pandas calls a column of objects whose cells cannot be changed in place.
_FIXED_CELLS = frozenset(
    [
        "boolean",
        "bytes",
        "categorical",
        "complex",
        "date",
        "datetime",
        "datetime64",
        "decimal",
        "empty",
        "floating",
        "integer",
        "mixed-integer-float",
        "period",
        "string",
        "time",
        "timedelta",
        "timedelta64",
    ]
)


@dataclass(frozen=True, kw_only=True)
class Licence:
    """What the terms of one source allow, as somebody read them on ``read_on`` at ``terms_url``."""

    storage: _Storage
    redistribute: bool = False
    publish_charts: bool = False
    allow_ml: bool = False
    allow_index: bool = False
    commercial: bool = False
    share_models: bool = False
    automated: bool = False  # False: files by hand only
    retention: _Retention = "unknown"
    terms_url: str
    read_on: date

    def __post_init__(self) -> None:
        """Refuse what could later pass for a permission, such as the text "no"."""
        for field in fields(self):
            value = getattr(self, field.name)
            if field.default is False and not isinstance(value, bool):
                raise SchemaError(f"licence, {field.name}: not a bool: {value!r}")
        for name, allowed in (("storage", get_args(_Storage)), ("retention", get_args(_Retention))):
            value = getattr(self, name)
            if not isinstance(value, str) or value not in allowed:  # pd.NA cannot be compared
                raise SchemaError(f"licence, {name}: {value!r} is none of {', '.join(allowed)}")
        if not isinstance(self.terms_url, str) or not self.terms_url.strip():
            raise SchemaError(f"licence, terms_url: no address: {self.terms_url!r}")
        if isinstance(self.read_on, datetime) or not isinstance(self.read_on, date):
            raise SchemaError(f"licence, read_on: not a day: {self.read_on!r}")


def _is_name(source: object) -> bool:
    return isinstance(source, str) and bool(source.strip())


def _holds(value: object, found: Callable[[type], bool]) -> bool:
    """Whether ``value``, or anything in its containers however deep, has a type that ``found`` accepts."""
    pending: list[Any] = [(value,)]
    seen: dict[int, object] = {}  # a container may hold itself
    while pending:
        items = pending.pop()
        kinds = set(map(type, items))  # one look for a million numbers
        if any(map(found, kinds)):
            return True
        nested = {kind for kind in kinds if issubclass(kind, _CONTAINERS) and not issubclass(kind, _OPAQUE)}
        for item in items if nested else ():
            if type(item) in nested and id(item) not in seen:
                seen[id(item)] = item
                pending.append((*item, *item.values()) if isinstance(item, Mapping) else item)
    return False


def _is_sourced(kind: type) -> bool:
    return issubclass(kind, Sourced)


def _is_cupy(kind: type) -> bool:
    """Whether the type is an array of CuPy, which is not imported for that."""
    return hasattr(kind, "shape") and any(base.__module__.partition(".")[0] == "cupy" for base in kind.__mro__)


def _is_data(kind: type) -> bool:
    return issubclass(kind, (Sourced, *_DATA, *_ARROW, *_BUFFERS)) or _is_cupy(kind)


def _binds_data(function: object) -> bool:
    """Whether a bound method or a ``partial`` carries data into the call."""
    if isinstance(function, functools.partial):
        return any(map(_binds_data, (function.func, *function.args, *function.keywords.values())))
    return _holds(function, _is_data) or _holds(getattr(function, "__self__", None), _is_data)


def _copy_table(table: pd.DataFrame | pd.Series, *, deep: bool) -> Any:
    """A copy of a frame or series that has its own cells, also where they are objects that can change."""
    copied: Any = table.copy(deep=deep)
    is_series = isinstance(copied, pd.Series)
    for position, dtype in enumerate([copied.dtype] if is_series else copied.dtypes):
        if dtype != np.dtype(object):
            continue
        column = copied if is_series else copied.iloc[:, position]
        if pd.api.types.infer_dtype(column, skipna=True) in _FIXED_CELLS:
            continue
        cells = pd.Series(copy.deepcopy(column.to_numpy()), index=column.index, name=column.name, dtype=object)
        if is_series:
            return cells.__finalize__(copied)
        copied.isetitem(position, cells)
    return copied


def _copy(value: Any, *, deep: bool = True) -> Any:
    """A copy whose changes in place do not reach ``value``; ``deep`` says it for the columns of a frame or series.

    Raises:
        DataArgumentError: The value cannot be copied.
    """
    try:
        if isinstance(value, (pd.DataFrame, pd.Series)):
            return _copy_table(value, deep=deep)
        return value.copy() if _is_cupy(type(value)) else copy.deepcopy(value)
    except Exception as error:  # whatever a copy of a foreign object raises
        raise DataArgumentError(
            f"a {type(value).__name__} cannot be copied ({error}); the copy is needed so that what is changed in place "
            "does not reach a value that is labelled with its sources"
        ) from error


@dataclass(frozen=True)
class Sourced[T]:
    """A value and the sources it came from; the empty set means that they are unknown.

    Two of them that hold frames cannot be compared with ``==``, and one that holds a frame cannot be hashed.
    """

    value: T
    sources: frozenset[str]

    def __post_init__(self) -> None:
        """Hold the sources as a frozenset; refuse what is no set of names, and a value that holds a ``Sourced``."""
        if not isinstance(self.sources, AbstractSet) or not all(map(_is_name, self.sources)):
            raise SchemaError(f"sources: not a set of non-empty texts: {self.sources!r}")
        if _holds(self.value, _is_sourced):
            raise SchemaError("a value that is or holds a Sourced value would hide its sources: take the values out")
        object.__setattr__(self, "sources", frozenset(map(str.__str__, self.sources)))


def from_frame(frame: pd.DataFrame) -> Sourced[pd.DataFrame]:
    """Take the sources of rows from their column ``source``.

    Use it on a frame as read from the store, or on the frame of a ``Batch``, before any other operation: it cannot see
    that an operation put values of another source into rows that kept their own name. So do not call it on the value
    of a derived result.

    Args:
        frame: The rows. It is not modified.

    Returns:
        A shallow copy of the frame with its sources: what is assigned to the caller's frame afterwards does not reach
        it, but a write through ``frame[column].array`` does. A cell that cannot be copied is a ``DataArgumentError``.
        Its sources are unknown (the empty set) without exactly one column ``source``, without
        a row, or with a value that is missing, blank or no text.

    Raises:
        SchemaError: ``frame`` is no ``DataFrame``.
    """
    if not isinstance(frame, pd.DataFrame):
        raise SchemaError(f"from_frame takes a pandas DataFrame, such as batch.frame, not a {type(frame).__name__}")
    names: list[Any] = []
    column = frame["source"] if "source" in frame.columns else None
    if isinstance(column, pd.Series):  # two columns of that name give a frame
        try:
            names = list(column.unique())
        except TypeError:  # a value that cannot be hashed is no name
            names = []
    known = all(map(_is_name, names))
    return Sourced(_copy(frame, deep=False), frozenset(names) if known else frozenset())


def derive[T](function: Callable[..., T], /, *inputs: object, **options: Any) -> Sourced[T]:
    """Call ``function`` on copies of the values of the inputs and keep their sources.

    The function gets a copy of the value of each ``Sourced`` input, so that what it changes in place stays in the
    result. All data must come as an input; several frames come one by one:
    ``derive(lambda *frames: pd.concat(frames), a, b)``.

    It does not see data that the function reaches by itself (a closure, a global, a file, a fitted model, a method of
    an object that holds data, such as ``frame.a.str.upper``), data inside an object of another kind given as an
    option, or a number computed from private data and given as an option.

    Args:
        function: It gets the plain values of the inputs, then the options. What it raises passes through.
        *inputs: The data, each a ``Sourced``. One that is not is passed as it is and makes the sources unknown.
        **options: Settings of the function, never data.

    Returns:
        The result with the union of the sources. They are unknown (the empty set) without an input, or when one input
        has none. A ``Sourced`` that the function returns is not nested: its sources count like those of an input.
        A container that holds one is refused with a ``SchemaError``.

    Raises:
        DataArgumentError: The function is not called, because an option is or holds data (a ``Sourced``, a frame, a
            series, an index, an array or a buffer), because a bound method or a ``partial`` given as ``function``
            carries such data, or because an input cannot be copied. It is a ``TypeError``.
    """
    if _binds_data(function):
        raise DataArgumentError("the function carries data, whose sources would be lost: pass the data as an input")
    for name, option in options.items():
        if _holds(option, _is_data):
            raise DataArgumentError(f"option {name!r} holds data, whose sources would be lost: pass it as an input")
    values = [_copy(item.value) if isinstance(item, Sourced) else item for item in inputs]
    sources = [item.sources if isinstance(item, Sourced) else frozenset() for item in inputs]
    result: Any = function(*values, **options)
    if isinstance(result, Sourced):
        sources.append(result.sources)
        result = result.value
    known = bool(inputs) and all(sources)
    return Sourced(result, frozenset().union(*sources) if known else frozenset())


def output_class(sources: frozenset[str], licences: Mapping[str, Licence]) -> OutputClass:
    """What of a result from these sources may be committed: the strictest source wins.

    Args:
        sources: The sources of the result; empty means unknown.
        licences: The licence of each source.

    Returns:
        "open" (interactive charts) when every source may be redistributed and its charts published, "chart-only"
        (static images and aggregates) when every source allows charts, else "local" (nothing). A source without a
        licence or with ``storage="none"``, and the empty set, are "local".

    Raises:
        SchemaError: ``sources`` is no set, such as a text or a ``Sourced`` itself, or ``licences`` is no mapping.
    """
    if not isinstance(sources, AbstractSet):
        raise SchemaError(
            f"output_class takes the set of sources, such as result.sources, not {type(sources).__name__}"
        )
    if not isinstance(licences, Mapping):
        raise SchemaError(f"output_class takes the licence of each source in a mapping, not {type(licences).__name__}")
    found = [licences.get(source) for source in sources]
    held = [licence for licence in found if isinstance(licence, Licence) and licence.storage != "none"]
    if not found or len(held) < len(found) or not all(licence.publish_charts for licence in held):
        return "local"
    return "open" if all(licence.redistribute for licence in held) else "chart-only"
