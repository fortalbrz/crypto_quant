"""The append-only store of the dated tables (design 6.3).

Files are only added, never changed or removed. A file is
``<root>/<table>/venue=<venue>/month=<YYYY-MM>/<stamp>-<8 hex>.parquet``.
The month is that of the time column of the table and the stamp is the latest ``retrieved_at`` of the rows of the file.
Duplicates of a key are resolved when the store is read.
"""

from __future__ import annotations

import logging
import os
import re
import secrets
from collections.abc import Iterable, Sequence
from dataclasses import asdict
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq

from crypto_quant.config.loader import Settings
from crypto_quant.errors import ConfigError, SchemaError, StorageError
from crypto_quant.models import TABLES, Batch, TableSchema, conform, empty_frame, utc

__all__ = ["Store", "open_store"]

logger = logging.getLogger(__name__)

# A venue is the name of a folder. Windows keeps the device names, and "none" is the folder of tables without a venue.
_VENUE = re.compile(r"(?!(?:con|prn|aux|nul|com[1-9]|lpt[1-9]|none)\Z)[a-z0-9][a-z0-9_-]*")
_MONTH = re.compile(r"month=([0-9]{4})-(0[1-9]|1[0-2])")


class Store:
    """The tables under one folder, and read-only copies of them in other folders."""

    def __init__(self, root: Path, extra: Iterable[Path] = ()) -> None:
        """Name the folders; nothing is made before the first ``append``.

        Args:
            root: Where rows are added. A folder that does not exist yet reads as empty.
            extra: Copies of a store that are read with it and never written. The root itself and a folder that is
                named twice are read once.

        Raises:
            ConfigError: A folder of ``extra`` does not exist.
        """
        self.root = Path(root)
        extras: dict[Path, None] = dict.fromkeys(Path(path).resolve() for path in extra)
        extras.pop(self.root.resolve(), None)
        for path in extras:
            try:
                found = path.is_dir()
            except OSError:  # such as a missing permission
                found = False
            if not found:
                raise ConfigError(f"paths.extra_stores names {path}, which is not a folder that can be read.")
        self._extra = tuple(extras)
        self._unreadable: set[Path] = set()

    def append(self, table: str, frame: pd.DataFrame) -> tuple[Path, ...]:
        """Add rows: one new file for each venue and month.

        Every file is written and synced under a temporary name before the first one gets its own name. Each file is
        there complete or not at all, but the call as a whole is not atomic: after a failure, some of its files can
        be there. Rows that were appended twice are read once, so to call again is safe.

        Rows that ``conform`` refuses and a venue that cannot be the name of a folder are a ``SchemaError``, with
        nothing written. A refusal of the disk is a ``StorageError``, with no temporary file left.

        Args:
            table: A name of ``TABLES``.
            frame: Rows that ``conform`` accepts. It is not modified.

        Returns:
            The new files, in the order of venue and month; none for a frame without rows.
        """
        rows = conform(table, frame)
        schema = TABLES[table]
        venues = rows["venue"] if "venue" in schema.columns else pd.Series("none", index=rows.index)
        if "venue" in schema.columns:
            for venue in venues.unique():
                _check_venue(venue)
        for name in rows.columns:
            # A zone that only equals UTC, such as that of dateutil, can be written as a path of this machine.
            zone = getattr(rows[name].dtype, "tz", UTC)
            if zone is not UTC:
                rows[name] = rows[name].dt.tz_convert(UTC)
        time = rows[schema.time_column].dt
        groups = rows.groupby([venues, time.year, time.month], sort=True)
        written: list[tuple[Path, Path]] = []
        try:
            for (venue, year, month), part in groups:  # pyrefly: ignore[not-iterable]
                folder = self.root / table / f"venue={venue}" / f"month={year:04d}-{month:02d}"
                folder.mkdir(parents=True, exist_ok=True)
                _write(folder, part, schema, written)
            for temporary, final in written:
                temporary.replace(final)
        except (OSError, pa.ArrowException) as error:
            raise StorageError(f"cannot write table {table} under {self.root}: {error}") from error
        finally:
            for temporary, _ in written:
                _discard(temporary)
        return tuple(final for _, final in written)

    def append_batch(self, table: str, batch: Batch) -> tuple[Path, ...]:
        """Add the frame of a batch and then its downloads, also when the frame is empty.

        Args:
            table: The table of the frame.
            batch: What a provider returned. Its gaps are not stored here.

        Returns:
            The new files of the table, then those of ``downloads``. It raises what ``append`` raises.
        """
        paths = self.append(table, batch.frame)
        columns = list(TABLES["downloads"].columns)
        return paths + self.append("downloads", pd.DataFrame([asdict(d) for d in batch.downloads], columns=columns))

    def read(
        self,
        table: str,
        *,
        venue: str | None = None,
        start: datetime | None = None,
        end: datetime | None = None,
        columns: Sequence[str] | None = None,
    ) -> pd.DataFrame:
        """Read the rows of a table from every store, each once.

        A versioned table is unique on its key plus ``retrieved_at``: every version is returned. In another table one
        row of each key is kept: a final bar before an open one (and before one without the flag), then
        ``pit = "seen"`` before ``"rule"``, then the latest ``retrieved_at``. What is still equal is decided by a fixed
        order: the own store first, then the name of the file. ``first_seen_at`` is the earliest of all duplicates.

        A range selects rows before duplicates are resolved. In ``trades``, whose key does not hold the time column,
        only the rows inside the range therefore compete. A damaged file is skipped, logged and listed by
        ``unreadable``.

        An unknown table or column, a venue that cannot be one or a table without that column, and a stamp without a
        time zone are a ``SchemaError``. A folder that cannot be listed and an extra store that is gone are a
        ``StorageError``.

        Args:
            table: A name of ``TABLES``.
            venue: Only this venue.
            start: Only rows whose time column is at or after this instant.
            end: Only rows whose time column is before this instant.
            columns: Only these columns, in this order. They change no row.

        Returns:
            The rows with the types and in the order of ``conform``, with a fresh index.
        """
        kinds = empty_frame(table).dtypes
        schema = TABLES[table]
        names = list(schema.columns) if columns is None else list(columns)
        if unknown := [name for name in names if name not in schema.columns]:
            raise SchemaError(f"table {table}: unknown column {', '.join(map(repr, unknown))}")
        if venue is not None:
            if "venue" not in schema.columns:
                raise SchemaError(f"table {table} has no column 'venue'")
            _check_venue(venue)
        bounds = tuple(None if stamp is None else utc(stamp) for stamp in (start, end))

        key = list(dict.fromkeys((*schema.key, "retrieved_at") if schema.versioned else schema.key))
        preference = [] if schema.versioned else [c for c in ("is_final", "pit", "retrieved_at") if c in schema.columns]
        needed = {*names, *key, *preference, schema.time_column} | ({"first_seen_at"} & set(schema.columns))
        if schema.versioned:  # to tell a copy from another content under the same version, every column is needed
            needed = set(schema.columns)
        decoded = [name for name in schema.columns if name in needed]

        parts = []
        for path in self._files(table, venue, *bounds):
            part = self._load(path, schema, decoded)
            if part is not None:
                parts.append(_between(part, schema.time_column, *bounds))
        if not parts:
            return empty_frame(table)[names]
        joined = pa.concat_tables(parts)
        del parts
        # Name the types that pandas would not give by itself: a count with a missing value would become float64.
        dtypes = {
            kind: kinds[name]
            for name, kind in schema.columns.items()
            if isinstance(kinds[name], pd.api.extensions.ExtensionDtype) and not pa.types.is_timestamp(kind)
        }
        rows = joined.to_pandas(types_mapper=dtypes.get, ignore_metadata=True, self_destruct=True, split_blocks=True)
        del joined
        for name, kind in schema.columns.items():
            if name in rows and pa.types.is_timestamp(kind):
                rows[name] = rows[name].dt.tz_convert(UTC)  # pyarrow gives another zone object, equal to UTC
        return _resolve(table, rows, key, preference)[names]

    def unreadable(self) -> tuple[Path, ...]:
        """The files that the reads of this object could not use, sorted."""
        return tuple(sorted(self._unreadable))

    def size(self, table: str | None = None) -> int:
        """Bytes of the files of the own root, without the extra stores.

        Args:
            table: Only this table.

        Returns:
            The sum of the sizes. An unknown table is a ``SchemaError``, a folder that cannot be read a
            ``StorageError``.
        """
        tables = TABLES if table is None else (table,)
        if table is not None:
            empty_frame(table)  # refuses an unknown table
        try:
            return sum(path.stat().st_size for name in tables for path in _layout(self.root / name))
        except OSError as error:
            raise StorageError(f"cannot read the size of {self.root}: {error}") from error

    def _files(self, table: str, venue: str | None, start: datetime | None, end: datetime | None) -> list[Path]:
        """The files to read, in the order that decides between equal rows: own store first, then the name."""
        if table == "instruments":
            start = end = None  # every month is read
        found: list[Path] = []
        for root in (self.root, *self._extra):
            try:
                paths = _layout(root / table, venue, start, end)
                # Asked after the listing: a store that is gone would otherwise look like one without rows.
                if root != self.root and not root.is_dir():
                    raise StorageError(f"the extra store {root} is gone")
            except OSError as error:
                raise StorageError(f"cannot list table {table} of {root}: {error}") from error
            found += sorted(paths, key=lambda path: (path.name, path))
        return found

    def _load(self, path: Path, schema: TableSchema, columns: list[str]) -> pa.Table | None:
        """The columns of one file, or None for a file that is damaged or does not fit the table."""
        try:
            with pq.ParquetFile(path, page_checksum_verification=True) as file:
                held = file.schema_arrow
                if len(held.names) == len(schema.columns) and {f.name: f.type for f in held} == dict(schema.columns):
                    part = file.read(columns=columns, use_threads=False)
                    # A damaged row count in the footer gives fewer rows without any other sign.
                    if part.num_rows == file.metadata.num_rows:
                        return part.replace_schema_metadata(None).select(columns)
                    problem = "it gives another number of rows than it says it holds"
                else:
                    problem = "its columns are not those of the table"
        except (OSError, ValueError, pa.ArrowException) as error:  # ValueError: a name in the footer that is no text
            problem = str(error)
        if path not in self._unreadable:
            self._unreadable.add(path)
            logger.warning("skipping the unreadable file %s: %s", path, problem)
        return None


def open_store(settings: Settings) -> Store:
    """The store that the configuration names: ``paths.store``, read with ``paths.extra_stores``.

    Args:
        settings: A loaded configuration.

    Returns:
        The store. A missing path and an extra store that does not exist are a ``ConfigError``.
    """
    return Store(settings.path("paths.store"), settings.paths("paths.extra_stores"))


def _check_venue(venue: str) -> None:
    if not isinstance(venue, str) or not _VENUE.fullmatch(venue):
        raise SchemaError(f"not a venue: {venue!r}; use lower-case letters, digits, '_' and '-'")


def _write(folder: Path, rows: pd.DataFrame, schema: TableSchema, written: list[tuple[Path, Path]]) -> None:
    """Write and sync one temporary file, and add it with the name it will get to ``written``."""
    stamp = rows["retrieved_at"].max()
    name = f"{stamp.year:04d}{stamp:%m%dT%H%M%S}"
    while True:
        final = folder / f"{name}-{secrets.token_hex(4)}.parquet"
        temporary = folder / f".{final.name}.tmp"
        try:
            handle = temporary.open("xb")
        except FileExistsError:
            continue
        with handle:
            written.append((temporary, final))  # from here on, a failure removes the temporary file
            # Only the holder of the temporary name can give the final name, so this check cannot be overtaken.
            if final.exists():
                written.pop()
                handle.close()
                temporary.unlink()
                continue
            columns = pa.schema(list(schema.columns.items()))
            table = pa.Table.from_pandas(rows, schema=columns, preserve_index=False).replace_schema_metadata(None)
            pq.write_table(table, handle, compression="zstd", write_page_checksum=True)
            handle.flush()
            os.fsync(handle.fileno())
        return


def _discard(temporary: Path) -> None:
    """Remove a temporary file that is still there; a disk that refuses even this is already being reported."""
    try:
        temporary.unlink(missing_ok=True)
    except OSError:
        logger.warning("cannot remove the temporary file %s", temporary)


def _entries(folder: Path) -> list[os.DirEntry[str]]:
    """What a folder holds; nothing when it does not exist. Any other failure is an ``OSError``."""
    try:
        with os.scandir(folder) as entries:
            return list(entries)
    except FileNotFoundError:
        return []


def _layout(
    folder: Path, venue: str | None = None, start: datetime | None = None, end: datetime | None = None
) -> list[Path]:
    """The files of one table in one store, without the months outside ``[start, end)``."""
    found = []
    for outer in _entries(folder):
        label, _, held = outer.name.partition("=")
        if label != "venue" or not (held == "none" or _VENUE.fullmatch(held)) or (venue and held != venue):
            continue
        if not outer.is_dir():
            continue
        for inner in _entries(Path(outer.path)):
            month = _MONTH.fullmatch(inner.name)
            if month is None or not inner.is_dir():
                continue
            year, number = int(month[1]), int(month[2])
            if start and (year, number) < (start.year, start.month):
                continue
            if end and (year, number, 1, 0, 0, 0, 0) >= (*end.timetuple()[:6], end.microsecond):
                continue
            found += [
                Path(entry.path)
                for entry in _entries(Path(inner.path))
                if entry.name.endswith(".parquet") and not entry.name.startswith(".") and not entry.is_dir()
            ]
    return found


def _between(table: pa.Table, column: str, start: datetime | None, end: datetime | None) -> pa.Table:
    """The rows with ``start <= column < end``."""
    kind = table.schema.field(column).type
    if start is not None:
        table = table.filter(pc.greater_equal(table[column], pa.scalar(start, kind)))  # pyrefly: ignore[missing-attribute]
    if end is not None:
        table = table.filter(pc.less(table[column], pa.scalar(end, kind)))  # pyrefly: ignore[missing-attribute]
    return table


def _resolve(table: str, rows: pd.DataFrame, key: list[str], preference: list[str]) -> pd.DataFrame:
    """Sort by the key, keep the best row of each and give it the earliest ``first_seen_at``.

    ``rows`` come in the fixed order of the files, which the stable sort keeps among equal rows.
    """
    # Descending: True before False, "seen" before "rule", the latest download first. Missing flags come last.
    order = rows.sort_values(key + preference, ascending=[True] * len(key) + [False] * len(preference), kind="stable")
    repeated = order.duplicated(key).to_numpy()
    if not repeated.any():
        return order.reset_index(drop=True)
    kept = order[~repeated].reset_index(drop=True)
    if "first_seen_at" in order:
        first = order["first_seen_at"].groupby(np.cumsum(~repeated)).min()
        kept["first_seen_at"] = first.reset_index(drop=True)
    if not preference:
        others = order.drop_duplicates([c for c in order if c != "first_seen_at"])
        if conflicts := int(others.duplicated(key).sum()):
            logger.warning(
                "table %s: left out %d row%s that another content has under the same key and retrieved_at",
                table,
                conflicts,
                "" if conflicts == 1 else "s",
            )
    return kept
