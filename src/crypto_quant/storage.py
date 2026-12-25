"""The append-only store of the dated tables (design 6.3).

Files are only added, never changed or removed. A file is
``<root>/<table>/venue=<venue>/month=<YYYY-MM>/<stamp>-<8 hex>.parquet``.
The month is that of the time column of the table and the stamp is the latest ``retrieved_at`` of the rows of the file.
Duplicates of a key are resolved when the store is read: an earlier value of a row that changed stays on disk and is
not returned.

A sound row is never left out without a word. A file whose content is damaged is skipped and reported; a file or folder
that cannot be read now is a ``StorageError``, because the same call later gives the rows.
"""

from __future__ import annotations

import errno
import logging
import os
import re
import secrets
import time
from collections.abc import Callable, Iterable, Sequence
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from functools import partial
from itertools import takewhile
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq

from crypto_quant._disk import free_bytes
from crypto_quant.config.loader import Settings
from crypto_quant.errors import ConfigError, SchemaError, StorageError
from crypto_quant.models import TABLES, Batch, TableSchema, _is_venue, conform, empty_frame, utc

__all__ = ["Store", "Summary", "open_store"]

logger = logging.getLogger(__name__)

_MONTH = re.compile(r"month=([0-9]{4})-(0[1-9]|1[0-2])")
# A file that another program holds for a moment is tried again: 0.38 seconds in all.
_DELAYS = (0.01, 0.02, 0.05, 0.1, 0.2)
# What the number of an OSError says of the content of a file, and not of the machine: a bad sector. Only outside
# Windows: Windows reports one as errno 13 or 22, so there it is a StorageError that names the file, which has to be
# moved by hand.
_DAMAGE = (errno.EIO,)
# What a file system says that cannot sync a folder, such as some network shares.
_NO_FOLDER_SYNC = (errno.EINVAL, errno.ENOTSUP, errno.EOPNOTSUPP)
# What decides between rows of one key that no preference tells apart: the first in ascending order.
_TIES = {"coverage": ("state", "reason", "detail")}  # "done" before "gap"
_SYNC_FOLDERS = os.name != "nt"  # Windows opens no folder; there the file system keeps the names


@dataclass(frozen=True)
class Summary:
    """What the files of one table say at their ends, of the own store and the extra ones together."""

    rows: int  # a row that was stored twice counts twice
    first: datetime | None  # of the time column of the table
    last: datetime | None
    bytes: int
    unreadable: tuple[Path, ...]  # their end is damaged or does not fit the table: only ``bytes`` counts them
    venues: tuple[str, ...]


class Store:
    """The tables under one folder, and read-only copies of them in other folders."""

    def __init__(self, root: Path, extra: Iterable[Path] = ()) -> None:
        """Name the folders; nothing is made before the first ``append``.

        Args:
            root: Where rows are added. A folder that does not exist yet reads as empty.
            extra: Copies of a store that are read with it and never written. The root itself and a folder that is
                named twice are read once.

        Raises:
            ConfigError: The root is something else than a folder, or a folder of ``extra`` does not exist.
        """
        self.root = Path(root)
        if _is_folder(self.root) is False:
            raise ConfigError(f"paths.store names {self.root}, which is not a folder.")
        extras: dict[Path, None] = dict.fromkeys(Path(path).resolve() for path in extra)
        extras.pop(self.root.resolve(), None)
        for path in extras:
            if not _is_folder(path):
                raise ConfigError(f"paths.extra_stores names {path}, which is not a folder that can be read.")
            if not any(_is_folder(path / table) for table in TABLES):
                logger.warning("the extra store %s holds no table: is it the folder that holds the tables?", path)
        self._extra = tuple(extras)
        self._unreadable: set[Path] = set()
        self._verified: dict[Path, tuple[int, int]] = {}  # size and mtime_ns of a file that was decoded whole
        self._named: set[Path] = set()  # skipped folders that were reported
        self._unsynced = False  # whether it was said that folders cannot be synced here

    def append(self, table: str, frame: pd.DataFrame) -> tuple[Path, ...]:
        """Add rows: one new file for each venue and month.

        Every file is written and synced under a temporary name before the first one gets its own name. Each file is
        there complete or not at all, but the call as a whole is not atomic: after a failure, some of its files can
        be there. Rows that were appended twice are read once, so to call again is safe.

        Rows that ``conform`` refuses and a venue that cannot be the name of a folder are a ``SchemaError``, with
        nothing written. A refusal of the disk is a ``StorageError``, with no temporary file left.

        Outside Windows the folders are synced after the last file got its name, so that the names survive a power
        loss. When that fails, the call raises ``StorageError`` although the files are there: call again, the rows are
        read once. A file system that cannot sync a folder at all gives one warning for each object and no error.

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
        changed: set[Path] = set()  # the folders whose entries have to reach the disk
        try:
            for (venue, year, month), part in groups:  # pyrefly: ignore[not-iterable]
                folder = self.root / table / f"venue={venue}" / f"month={year:04d}-{month:02d}"
                changed |= _to_sync(folder)  # asked before the folders are made
                folder.mkdir(parents=True, exist_ok=True)
                _write(folder, part, schema, written)
            for temporary, final in written:
                _retried(partial(temporary.replace, final))
            if _SYNC_FOLDERS:
                for folder in sorted(changed, key=lambda path: (-len(path.parts), path)):  # the deepest first
                    self._sync(folder)
        except (OSError, pa.ArrowException) as error:
            raise StorageError(f"cannot write table {table} under {self.root}: {error}") from error
        finally:
            for temporary, _ in written:
                _discard(temporary)
        return tuple(final for _, final in written)

    def _sync(self, folder: Path) -> None:
        """Sync a folder; where the file system cannot do that, warn once."""
        try:
            _sync_folder(folder)
        except OSError as error:
            if error.errno not in _NO_FOLDER_SYNC:
                raise
            if not self._unsynced:
                self._unsynced = True
                logger.warning("%s cannot sync folders, so a power loss can lose new files: %s", self.root, error)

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
        ``pit = "seen"`` before ``"rule"``, then the latest ``retrieved_at``. In ``coverage``, a done row is then before
        a gap, then ``reason`` and ``detail`` in the order of text. What is still equal is decided by a fixed order: the
        own store first, then the name of the file. ``first_seen_at`` is the earliest of all duplicates: it
        says since when the key is known, not since when the value that is returned is. An earlier value of a row that
        changed stays on disk and is not returned.

        A range selects rows before duplicates are resolved. In ``trades``, whose key does not hold the time column,
        only the rows inside the range therefore compete.

        A file that is damaged or does not fit the table is skipped, logged and listed by ``unreadable``. Before its
        first use by this object, and again after it changed, a file is decoded whole, so that ``columns`` never
        decides whether it counts.

        An unknown table or column, a venue that cannot be one or a table without that column, and a stamp without a
        time zone are a ``SchemaError``. A folder or file that cannot be read now (no permission, held by another
        program, too many open files, gone since it was listed) and an extra store that is gone are a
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
        if isinstance(columns, str):
            raise SchemaError(f"table {table}: columns is a list of names, not the text {columns!r}")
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
        ties = list(_TIES.get(table, ()))
        needed = {*names, *key, *preference, *ties, schema.time_column} | ({"first_seen_at"} & set(schema.columns))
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
        return _resolve(table, rows, key, preference, ties)[names]

    def unreadable(self) -> tuple[Path, ...]:
        """The damaged files that the reads of this object skipped and did not read well since, sorted.

        A file that is gone is not listed.
        """
        for path in tuple(self._unreadable):
            try:
                path.lstat()
            except FileNotFoundError:
                self._unreadable.discard(path)
            except OSError:  # it cannot be looked at now, which is not gone
                pass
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

    def summary(self, table: str) -> Summary:
        """Say what is stored of a table without reading its rows: only the end of each file is looked at.

        A sound end does not say that the rows before it are sound; ``read`` finds that. A row that was stored twice
        counts twice here, and is read once.

        Args:
            table: A name of ``TABLES``.

        Returns:
            The sums over all files. An unknown table is a ``SchemaError``, a file or folder that cannot be read now a
            ``StorageError``.
        """
        empty_frame(table)  # refuses an unknown table
        rows = size = 0
        stamps: list[datetime] = []
        unreadable = []
        venues = set()
        for path in self._files(table, None, None, None):
            found, _ = _judged(path, partial(_footer, path, TABLES[table]))
            try:
                size += path.stat().st_size
            except OSError as error:
                raise StorageError(f"cannot read the size of {path}: {error}") from error
            venues.add(path.parent.parent.name.partition("=")[2])
            if found is None:
                unreadable.append(path)
                continue
            rows += found[0]
            stamps += found[1]
        ends = (min(stamps), max(stamps)) if stamps else (None, None)
        return Summary(rows, *ends, size, tuple(sorted(unreadable)), tuple(sorted(venues)))

    def free_bytes(self) -> int:
        """The bytes that are free on the disk of the root, which may not exist yet.

        Returns:
            The count. A disk that does not say it is a ``StorageError``.
        """
        try:
            return free_bytes(self.root)
        except OSError as error:
            raise StorageError(f"cannot read the free space of the disk of {self.root}: {error}") from error

    def _files(self, table: str, venue: str | None, start: datetime | None, end: datetime | None) -> list[Path]:
        """The files to read, in the order that decides between equal rows: own store first, then the name."""
        if table == "instruments":
            start = end = None  # every month is read
        found: list[Path] = []
        for root in (self.root, *self._extra):
            skipped: list[Path] = []
            try:
                paths = _layout(root / table, venue, start, end, skipped)
                # Asked after the listing: a store that is gone would otherwise look like one without rows.
                if root != self.root and not root.is_dir():
                    raise StorageError(f"the extra store {root} is gone")
                self._report(skipped)
            except OSError as error:
                raise StorageError(f"cannot list table {table} of {root}: {error}") from error
            found += sorted(paths, key=lambda path: (path.name, path))
        return found

    def _report(self, skipped: list[Path]) -> None:
        """Warn once for each folder about ``.parquet`` files which no read looks at.

        A skipped folder is named. Of files that lie loose in a folder that is read, one file is named: its folder can
        hold sound months too.
        """
        for path in skipped:
            loose = not path.is_dir()
            folder = path.parent if loose else path
            if folder not in self._named and (loose or any(found.is_file() for found in path.rglob("*.parquet"))):
                self._named.add(folder)
                what = "the file is not where the store looks" if loose else "the folder does not fit the layout"
                logger.warning("not read, %s: %s: move what belongs to the store", what, path)

    def _load(self, path: Path, schema: TableSchema, columns: list[str]) -> pa.Table | None:
        """The columns of one file, or None for a file whose content is damaged or does not fit the table."""
        part, problem = _judged(path, partial(self._decode, path, schema, columns))
        if part is not None:
            self._unreadable.discard(path)
            return part
        self._verified.pop(path, None)
        if path not in self._unreadable:
            self._unreadable.add(path)
            logger.warning("skipping the unreadable file %s: %s", path, problem)
        return None

    def _decode(self, path: Path, schema: TableSchema, columns: list[str]) -> pa.Table:
        """One pass over a file: it decodes every column the first time, to find damage, and later what is asked."""
        with path.open("rb") as handle:  # opened here, so that a refusal keeps its number
            state = os.fstat(handle.fileno())
            mark = (state.st_size, state.st_mtime_ns)
            with pq.ParquetFile(handle, page_checksum_verification=True) as file:
                _check_columns(file, schema)
                if self._verified.get(path) == mark or len(columns) == len(schema.columns):
                    read = file.read(columns=columns, use_threads=False)
                    chunks = {name: read.column(name).chunks for name in columns}
                else:  # decode every column to find damage, in batches so that only the asked ones are held
                    batches = [batch.select(columns) for batch in file.iter_batches(use_threads=False)]
                    chunks = {name: [batch.column(name) for batch in batches] for name in columns}
                # One schema for every file: what a file says beyond names and types must not stop the joining.
                part = pa.table({name: pa.chunked_array(chunks[name], type=schema.columns[name]) for name in columns})
                # A damaged row count in the footer gives fewer rows without any other sign.
                if part.num_rows != file.metadata.num_rows:
                    raise _UnfitError("it gives another number of rows than it says it holds")
        self._verified[path] = mark
        return part


class _UnfitError(Exception):
    """A file that reads without an error and is not one of the table."""


def _judged[T](path: Path, action: Callable[[], T]) -> tuple[T | None, str]:
    """What an action reads from a file, or None and the problem when the content is damaged or does not fit."""
    try:
        return _retried(action), ""
    except MemoryError:  # that of pyarrow is also an ArrowException
        raise
    except OSError as error:
        # pyarrow reports damage as an OSError without a number.
        if error.errno is not None and error.errno not in _DAMAGE:
            raise StorageError(f"cannot read {path}: {error}") from error
        return None, str(error)
    except (UnicodeDecodeError, pa.ArrowException, _UnfitError) as error:  # the first: a name in a damaged footer
        return None, str(error)


def _check_columns(file: pq.ParquetFile, schema: TableSchema) -> None:
    held = file.schema_arrow
    if len(held.names) != len(schema.columns) or {f.name: f.type for f in held} != dict(schema.columns):
        raise _UnfitError("its columns are not those of the table")


def _footer(path: Path, schema: TableSchema) -> tuple[int, list[datetime]]:
    """How many rows a file says it holds, and the earliest and latest stamps of its parts."""
    with path.open("rb") as handle, pq.ParquetFile(handle) as file:
        _check_columns(file, schema)
        at = file.schema_arrow.get_field_index(schema.time_column)
        said = [file.metadata.row_group(n).column(at).statistics for n in range(file.metadata.num_row_groups)]
        try:
            if all(found is not None and found.has_min_max for found in said):
                stamps = [stamp for found in said for stamp in (found.min, found.max)]
            else:  # another writer left the ends out
                column = file.read(columns=[schema.time_column], use_threads=False).column(0)
                stamps = [stamp for stamp in pc.min_max(column).as_py().values() if stamp is not None]  # pyrefly: ignore[missing-attribute]
        except (OverflowError, ValueError) as error:  # a damaged stamp, of a year that Python does not have
            raise _UnfitError(str(error)) from error
        return file.metadata.num_rows, [utc(stamp) for stamp in stamps]


def _retried[T](action: Callable[[], T]) -> T:
    """Do it, and again after a short wait while another program holds the file."""
    for delay in _DELAYS:
        try:
            return action()
        except PermissionError:
            time.sleep(delay)
    return action()


def _is_folder(path: Path) -> bool | None:
    """Whether the path is a folder; None where there is nothing at all, False also where it cannot be looked at."""
    try:
        if not path.exists(follow_symlinks=False):
            return None
        return path.is_dir()
    except OSError:  # such as a missing permission
        return False


def _to_sync(folder: Path) -> set[Path]:
    """The folders to sync after a file was added in ``<root>/<table>/<venue>/<month>``.

    The whole chain up to the root, because another writer may have made a folder and not synced it yet, and the
    parent of every level that does not exist yet.
    """
    missing = takewhile(lambda level: not level.exists(), (folder, *folder.parents))
    return {folder, *folder.parents[:3], *(level.parent for level in missing)}


def _sync_folder(folder: Path) -> None:
    """Have the names that a folder holds reach the disk."""
    number = os.open(folder, os.O_RDONLY)
    try:
        os.fsync(number)
    finally:
        os.close(number)


def open_store(settings: Settings) -> Store:
    """The store that the configuration names: ``paths.store``, read with ``paths.extra_stores``.

    Args:
        settings: A loaded configuration.

    Returns:
        The store. A missing path and an extra store that does not exist are a ``ConfigError``.
    """
    return Store(settings.path("paths.store"), settings.paths("paths.extra_stores"))


def _check_venue(venue: str) -> None:
    if not isinstance(venue, str) or not _is_venue(venue):
        raise SchemaError(f"not a venue: {venue!r}; use lower-case letters, digits and '_'")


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
    """What a folder holds."""
    with os.scandir(folder) as entries:
        return list(entries)


def _is_listable(entry: os.DirEntry[str]) -> bool:
    """Whether an entry with a name of the layout is a folder to read; a plain file is not.

    Neither of the two is a link without a target, or what was removed since it was listed: an ``OSError``.
    """
    if entry.is_dir():
        return True
    if entry.is_file():
        return False
    raise FileNotFoundError(errno.ENOENT, "gone, or a link without a target", entry.path)


def _is_stray(entry: os.DirEntry[str]) -> bool:
    """Whether an entry that is not of the layout could hide rows: a folder, or a file of the store out of place."""
    return entry.is_dir() or (entry.name.endswith(".parquet") and not entry.name.startswith("."))


def _layout(
    folder: Path,
    venue: str | None = None,
    start: datetime | None = None,
    end: datetime | None = None,
    skipped: list[Path] | None = None,
) -> list[Path]:
    """The files of one table in one store, without the months outside ``[start, end)``.

    What is not of the layout and could hold rows is added to ``skipped``.
    """
    skipped = [] if skipped is None else skipped
    found = []
    try:
        outers = _entries(folder)
    except FileNotFoundError:
        # Only a link can be there and still not listable. Another folder was made since, by the first writer.
        if folder.is_symlink() or folder.is_junction():
            raise
        return []  # a table without rows
    for outer in outers:
        label, _, held = outer.name.partition("=")
        if label != "venue" or not (held == "none" or _is_venue(held)):
            if _is_stray(outer):
                skipped.append(Path(outer.path))
            continue
        if (venue and held != venue) or not _is_listable(outer):
            continue
        for inner in _months(Path(outer.path), start, end, skipped):
            for entry in _entries(inner):
                if entry.is_dir():
                    skipped.append(Path(entry.path))
                elif entry.name.endswith(".parquet") and not entry.name.startswith("."):
                    found.append(Path(entry.path))
    return found


def _months(folder: Path, start: datetime | None, end: datetime | None, skipped: list[Path]) -> list[Path]:
    """The month folders of a venue folder that ``[start, end)`` touches."""
    found = []
    for inner in _entries(folder):
        month = _MONTH.fullmatch(inner.name)
        if month is None:
            if _is_stray(inner):
                skipped.append(Path(inner.path))
            continue
        year, number = int(month[1]), int(month[2])
        if start and (year, number) < (start.year, start.month):
            continue
        if end and (year, number, 1, 0, 0, 0, 0) >= (*end.timetuple()[:6], end.microsecond):
            continue
        if _is_listable(inner):
            found.append(Path(inner.path))
    return found


def _between(table: pa.Table, column: str, start: datetime | None, end: datetime | None) -> pa.Table:
    """The rows with ``start <= column < end``."""
    kind = table.schema.field(column).type
    if start is not None:
        table = table.filter(pc.greater_equal(table[column], pa.scalar(start, kind)))  # pyrefly: ignore[missing-attribute]
    if end is not None:
        table = table.filter(pc.less(table[column], pa.scalar(end, kind)))  # pyrefly: ignore[missing-attribute]
    return table


def _resolve(table: str, rows: pd.DataFrame, key: list[str], preference: list[str], ties: list[str]) -> pd.DataFrame:
    """Sort by the key, keep the best row of each and give it the earliest ``first_seen_at``.

    ``rows`` come in the fixed order of the files, which the stable sort keeps among equal rows.
    """
    # Descending: True before False, "seen" before "rule", the latest download first. Missing flags come last.
    ascending = [True] * len(key) + [False] * len(preference) + [True] * len(ties)
    order = rows.sort_values(key + preference + ties, ascending=ascending, kind="stable")
    repeated = order.duplicated(key).to_numpy()
    if not repeated.any():
        return order.reset_index(drop=True)
    kept = order[~repeated].reset_index(drop=True)
    if "first_seen_at" in order:
        first = order["first_seen_at"].groupby(np.cumsum(~repeated)).min()
        kept["first_seen_at"] = first.reset_index(drop=True)
    if not preference:
        others = order.drop_duplicates([c for c in order if c != "first_seen_at"])
        conflicts = others[others.duplicated(key)]
        if len(conflicts):
            logger.warning(
                "table %s: left out %d row%s that another content has under the same key and retrieved_at, such as %s",
                table,
                len(conflicts),
                "" if len(conflicts) == 1 else "s",
                ", ".join(f"{name}={conflicts[name].iloc[0]}" for name in key),
            )
    return kept
