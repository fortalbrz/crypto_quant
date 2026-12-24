"""Licences of data sources, and values that remember which sources they came from (design 7.1 and 15.1).

The repository is public, so the unknown counts as private: a permission that nobody gave is ``False``, and an empty
set of sources means "unknown", which is never published. A source is named by provider and endpoint family, such as
"binance:rest".
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Set as AbstractSet, ValuesView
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


@dataclass(frozen=True)
class Sourced[T]:
    """A value and the sources it came from; the empty set means that they are unknown."""

    value: T
    sources: frozenset[str]

    def __post_init__(self) -> None:
        """Hold the sources as a frozenset; refuse a text, a list, a blank name and a ``Sourced`` value."""
        if not isinstance(self.sources, AbstractSet) or not all(map(_is_name, self.sources)):
            raise SchemaError(f"sources: not a set of non-empty texts: {self.sources!r}")
        if isinstance(self.value, Sourced):
            raise SchemaError("a Sourced value inside a Sourced value would hide its sources")
        object.__setattr__(self, "sources", frozenset(self.sources))


def from_frame(frame: pd.DataFrame) -> Sourced[pd.DataFrame]:
    """Take the sources of rows from their column ``source``.

    Use it on a frame as read from the store, or on the frame of a ``Batch``, before any other operation: it cannot see
    that an operation put values of another source into rows that kept their own name.

    Args:
        frame: The rows. It is not modified.

    Returns:
        The same frame with its sources. They are unknown (the empty set) without exactly one column ``source``, without
        a row, or with a value that is missing, blank or no text.
    """
    names: list[object] = []
    column = frame["source"] if "source" in frame.columns else None
    if isinstance(column, pd.Series):  # two columns of that name give a frame
        try:
            names = list(column.unique())
        except TypeError:  # a value that cannot be hashed is no name
            names = []
    known = all(map(_is_name, names))
    return Sourced(frame, frozenset(str(name) for name in names) if known else frozenset())


def _holds_data(option: object, seen: dict[int, object]) -> bool:
    if isinstance(option, (Sourced, *_DATA, *_ARROW)):
        return True
    if any(base.__module__.partition(".")[0] == "cupy" for base in type(option).__mro__):
        return hasattr(option, "shape")
    if not isinstance(option, (list, tuple, AbstractSet, Mapping, ValuesView)) or id(option) in seen:
        return False
    seen[id(option)] = option  # a container may hold itself
    items = (*option, *option.values()) if isinstance(option, Mapping) else option
    return any(_holds_data(item, seen) for item in items)


def derive[T](function: Callable[..., T], /, *inputs: object, **options: Any) -> Sourced[T]:
    """Call ``function`` on the values of the inputs and keep their sources.

    It does not see data that the function reaches by itself (a closure, a global, a ``partial``, a file) or that an
    option holds inside an object of another kind: all data must come as an input.

    Args:
        function: It gets the plain values of the inputs, then the options. What it raises passes through.
        *inputs: The data, each a ``Sourced``. One that is not is passed as it is and makes the sources unknown.
        **options: Settings of the function, never data.

    Returns:
        The result with the union of the sources. They are unknown (the empty set) without an input, or when one input
        has none. A ``Sourced`` that the function returns is not nested: its sources count like those of an input.

    Raises:
        DataArgumentError: An option is, or holds in a list, tuple, set or mapping, a ``Sourced``, a frame, a series,
            an index or an array. It is a ``TypeError``; the function is not called.
    """
    for name, option in options.items():
        if _holds_data(option, {}):
            raise DataArgumentError(f"option {name!r} holds data, whose sources would be lost: pass it as an input")
    values = [item.value if isinstance(item, Sourced) else item for item in inputs]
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
    """
    found = [licences.get(source) for source in sources]
    held = [licence for licence in found if isinstance(licence, Licence) and licence.storage != "none"]
    if not found or len(held) < len(found) or not all(licence.publish_charts for licence in held):
        return "local"
    return "open" if all(licence.redistribute for licence in held) else "chart-only"
