"""``crypto-quant data fetch | status | gaps | licences``: load the past, and look at what is stored (private)."""

from __future__ import annotations

import sys
from collections.abc import Generator, Mapping, Sequence
from contextlib import contextmanager, redirect_stdout
from dataclasses import asdict
from datetime import UTC, date, datetime, time
from functools import partial
from pathlib import Path
from typing import Annotated, Any, NoReturn

import pandas as pd
import typer

from crypto_quant import _ui
from crypto_quant._redact import clean
from crypto_quant.cli import config_cmds, provider_cmds
from crypto_quant.cli._app import ConfigOption, JsonOption, app, guard, print_json
from crypto_quant.config.loader import Settings, load_settings
from crypto_quant.config.secrets import Env
from crypto_quant.coverage import Coverage, Interval, subtract
from crypto_quant.errors import ConfigError, CryptoQuantError, DataNotFoundError, SchemaError, StorageError
from crypto_quant.fetch import OPTION_TRADES, Estimate, FetchReport, _is_begun, _missing_days, fetch_trades
from crypto_quant.instruments import InstrumentSpec
from crypto_quant.licence import Licence
from crypto_quant.models import TABLES, Batch, SystemClock
from crypto_quant.providers import registry
from crypto_quant.providers.base import TradeSource
from crypto_quant.providers.deribit import BLOCK_DELAY, option_scopes
from crypto_quant.storage import Store, open_store

data_app = typer.Typer(help="Fetch data and look at what is stored.", no_args_is_help=True)
app.add_typer(data_app, name="data")

_NOT_DATA = ("downloads", "coverage")  # tables about the fetching: also a source that gave no row has rows there
_STOPPED: Mapping[str, str] = {
    "estimate": "refused: after this download, less than [recorder] min_free_gb would stay free",
    "disk": "stopped: less than [recorder] min_free_gb is free on the disk of the store",
    "failures": "stopped: no answer for {scope} on each day from {first} to {last}. Try later, choose a later --start, "
    "or raise [recorder] max_failed_days",
}


@data_app.command()
def fetch(
    source: Annotated[str, typer.Option("--source", help="The provider, such as deribit.", show_default=False)],
    table: Annotated[str, typer.Option("--table", help="The table: trades.", show_default=False)],
    start: Annotated[str, typer.Option("--start", help="The first day, YYYY-MM-DD, in UTC.", show_default=False)],
    resume: Annotated[bool, typer.Option("--resume", help="Go on with a download that was begun.")] = False,
    dry_run: Annotated[bool, typer.Option("--dry-run", help="Print the missing days and ask for nothing.")] = False,
    config: ConfigOption = None,
    as_json: JsonOption = False,
) -> None:
    """Load the past of a table, day by day up to now, and refuse when it does not fit on the disk."""
    stdout = sys.stdout  # the code of a provider is given another one
    now = SystemClock().now()
    first = _first_day(start, now)
    _check_names(source, table)
    begin = f"crypto-quant data fetch --source {source} --table {table} --start {start}"
    begin += "" if config is None else f' --config "{config}"'
    again = f"{begin} --resume"
    seen: list[Estimate] = []
    progress = _Progress()

    def confirm(found: Estimate) -> bool:
        """Say what the download needs; nobody is asked, as this also runs from a script."""
        seen.append(found)
        progress.end()
        with redirect_stdout(sys.stderr if as_json else stdout):
            _show_estimate(found, settings)
        return found.allowed

    with guard(), _settings_of(config, as_json) as settings:
        entry = _entry(source, table, settings)
        keys = settings.table("recorder")
        scopes = option_scopes(keys["option_assets"], keys["option_settlements"])
        store = open_store(settings)
        coverage = Coverage(store)
        begun = _is_begun(coverage, source, scopes, first, now)
        today = now.astimezone().date()
        report = None
        if dry_run:
            days = _missing_days(coverage, source, scopes, first, now).values()
            plan = {
                scope: (sum(scope in day for day in days), coverage.missing(OPTION_TRADES, source, scope, (first, now)))
                for scope in scopes
            }
            with _foreign(settings.env):
                refusal = registry._standing(source, entry, settings, today).refusal
            show = partial(_show_plan, plan, refusal, again if begun else begin)
        else:
            with _foreign(settings.env):
                registry._table_for_factory(source, entry, settings, today)  # what the file does not allow ends here
            if begun and not resume:
                _wrong_use(f"this download was begun before; to go on with it, add --resume: {again}")
            if entry.network:  # before the factory: it may already ask
                provider_cmds._announce(source, as_json, stdout)
            with _foreign(settings.env):
                provider = registry.build(source, settings, {source: entry}, today=today)
                asked = _Asked(provider, settings.env) if isinstance(provider, TradeSource) else None
                if asked is not None and asked.name != source:  # the store would have it as another venue
                    raise ConfigError(
                        f"the source of {source!r} calls itself {asked.name!r}, so it cannot be used: both names have "
                        "to be the same. Report this to its author."
                    )
            if asked is None:
                _wrong_use(f"{source} is no source of trades")
            try:
                report = fetch_trades(
                    asked,
                    store,
                    scopes=scopes,
                    start=first,
                    end=now,
                    now=now,
                    settle=BLOCK_DELAY,  # that of Deribit; no other source with option scopes is known
                    estimate_days=keys["estimate_days"],
                    max_failed_days=keys["max_failed_days"],
                    min_free_gb=keys["min_free_gb"],
                    confirm=confirm,
                    free_bytes=store.free_bytes,
                    progress=progress,
                )
            except DataNotFoundError as error:  # the source does not know the scope
                progress.end()
                _wrong_use(f"{error}; [recorder] asks for {', '.join(scopes)}")
            except (SchemaError, StorageError) as error:  # of our store, which may name what stands in a row
                raise type(error)(settings.env.redact(str(error))) from None
            finally:
                progress.end()
            show = partial(_show_report, report, seen, _begins(store, source, report, first), again, settings.env)
    show(as_json)
    if report is None:
        return
    if report.stopped in {"estimate", "disk"}:
        raise typer.Exit(5)
    if report.gaps or report.stopped:
        raise typer.Exit(4)


@data_app.command()
def status(config: ConfigOption = None, as_json: JsonOption = False) -> None:
    """Show rows, first and last day, and bytes of each stored table, as the ends of its files say."""
    with guard(), _settings_of(config, as_json) as settings:
        store = open_store(settings)
        found = {table: store.summary(table) for table in TABLES}
    if as_json:
        print_json(
            {
                table: {
                    "rows": one.rows,
                    "first": _iso(one.first),
                    "last": _iso(one.last),
                    "bytes": one.bytes,
                    "unreadable_footers": [str(path) for path in one.unreadable],
                }
                for table, one in found.items()
            }
        )
        return
    rows = [
        (table, one.rows, _day(one.first), _day(one.last), one.bytes, len(one.unreadable))
        for table, one in found.items()
        if one.bytes or one.unreadable
    ]
    if not rows:
        _ui.info(f"nothing is stored in {store.root}")
        return
    columns = ["table", "rows", "first day", "last day", "bytes", "unreadable footers"]
    _ui.show(_ui.table(pd.DataFrame(rows, columns=columns)))
    _ui.info("rows: a row that was stored twice counts twice; when it is read, it comes once")
    _ui.info("unreadable footers: only the end of each file was read; other damage shows when the rows are read")
    for one in found.values():
        for path in one.unreadable:
            _ui.problem(f"unreadable footer: {path}")


@data_app.command()
def gaps(
    item: Annotated[
        str | None, typer.Option("--item", help="Only this item, such as option_trades.", show_default=False)
    ] = None,
    config: ConfigOption = None,
    as_json: JsonOption = False,
) -> None:
    """List what was asked for, did not come and is not done since, with the reason."""
    with guard(), _settings_of(config, as_json) as settings:
        frame = Coverage(open_store(settings)).gaps(item)
    rows = [
        {
            name: _iso(value) if isinstance(value, datetime) else clean(value, settings.env)
            for name, value in row.items()
            if name != "retrieved_at"
        }
        | {"asked_at": _iso(row["retrieved_at"])}
        for row in frame.to_dict("records")
    ]
    if as_json:
        print_json(rows)
    elif rows:
        _ui.show(_ui.table(pd.DataFrame(rows)))
    else:
        _ui.info("no gap is recorded" if item is None else f"no gap is recorded for the item {item!r}")


@data_app.command()
def licences(config: ConfigOption = None, as_json: JsonOption = False) -> None:
    """List what each source allows, and what you have to delete when an account is closed."""
    with guard(), _settings_of(config, as_json) as settings:
        store = open_store(settings)
        venues = {venue for table in TABLES if table not in _NOT_DATA for venue in store.summary(table).venues}
        failed: dict[str, str] = {}
        entries = {**registry._BUILT_IN, **registry._plugins(failed=failed)}
        found: dict[str, Licence] = {}
        for name, entry in entries.items():
            try:
                found |= registry._licences_of(name, entry)
            except Exception as error:  # whatever an entry of somebody else holds
                failed[name] = _text_of(error)
        rows = [
            {
                "source": clean(name, settings.env),
                "storage": licence.storage,
                "retention": licence.retention,
                "automated": licence.automated,
                "stored": _is_stored(name.partition(":")[0], venues),
                "terms": clean(licence.terms_url, settings.env),
            }
            for name, licence in found.items()
        ]
        for name in sorted(failed.keys() - dict(settings.unchecked)):  # loading the settings has said why
            _ui.error(f"plugin {name!r}: {clean(failed[name], settings.env)}")
    if as_json:
        print_json(rows)
        return
    words = {True: "yes", False: "no", None: "not known"}
    shown = [{**row, "automated": provider_cmds._yes(row["automated"]), "stored": words[row["stored"]]} for row in rows]
    _ui.show(_ui.table(pd.DataFrame(shown)))
    _ui.info("stored: whether the store holds rows of the venue, from whichever of its sources")


@contextmanager
def _settings_of(config: Path | None, as_json: bool) -> Generator[Settings]:
    """The settings; inside, what the code of a plugin prints goes to standard error."""
    path = config_cmds._located(config, may_offer=not as_json)  # it may ask: standard output is still its own
    with redirect_stdout(sys.stderr):
        yield load_settings(path)


def _text_of(error: BaseException) -> str:
    """What an error of somebody else says, not yet cleaned."""
    try:
        return str(error) if isinstance(error, CryptoQuantError) else f"{type(error).__name__}: {error}"
    except Exception:  # its text is code of somebody else too
        return f"{type(error).__name__}, whose text cannot be read"


@contextmanager
def _foreign(env: Env) -> Generator[None]:
    """Around the code of a provider: whatever it raises becomes an error of the package with a cleaned text.

    A configuration error and data that is not there stay what they are, for the exit code. Ctrl+C passes.
    """
    try:
        yield
    except KeyboardInterrupt:
        raise
    except BaseException as error:
        kinds = (ConfigError, DataNotFoundError)
        kind = next((kind for kind in kinds if isinstance(error, kind)), CryptoQuantError)
        raise kind(clean(_text_of(error), env)) from None


class _Asked:
    """A source of trades, asked with ``_foreign`` around it; ``fetch_trades`` needs no more of it."""

    def __init__(self, source: TradeSource, env: Env) -> None:
        self.name, self.licences = source.name, source.licences
        self._source, self._env = source, env

    def trades(self, scope: InstrumentSpec | str, start: datetime, end: datetime) -> Batch:
        with _foreign(self._env):
            return self._source.trades(scope, start, end)


def _wrong_use(message: str) -> NoReturn:
    _ui.error(message)
    raise typer.Exit(2)


def _first_day(text: str, now: datetime) -> datetime:
    """The start of the day that ``--start`` names; it lies before today, so that the period holds a whole day."""
    try:
        day = date.fromisoformat(text)
    except ValueError:
        day = None
    if day is None or day.isoformat() != text:  # Python also reads 20250101 and 2025-W01-1
        _wrong_use(f"--start is a day, YYYY-MM-DD, not {text!r}")
    if day > now.date():
        _wrong_use(f"--start {text} is in the future; today is {now.date()} in UTC")
    if day == now.date():
        _wrong_use(f"--start {text} is today in UTC: the period holds no whole day yet")
    return datetime.combine(day, time(), UTC)


def _check_names(source: str, table: str) -> None:
    """Refuse a provider or a table that is not there, or that this release cannot fetch."""
    known = sorted(registry._installed_names())
    if source not in known:
        _wrong_use(f"there is no provider {source!r}; known: {', '.join(known)}")
    if table not in TABLES:
        _wrong_use(f"there is no table {table!r}; known: {', '.join(TABLES)}")
    if table != "trades":
        _wrong_use(f"this release cannot fetch the table {table} yet, only trades")


def _entry(source: str, table: str, settings: Settings) -> registry.ProviderEntry:
    """The entry of the provider that ``--source`` names, when it serves the table."""
    failed = dict(settings.unchecked)
    entry = registry._BUILT_IN.get(source) or registry._plugins({source}, failed).get(source)
    if entry is None or source in failed:
        raise ConfigError(f"the provider {source!r} cannot be used: {clean(failed.get(source, ''), settings.env)}")
    tables = entry.tables
    if not isinstance(tables, (tuple, list, set, frozenset)) or not all(isinstance(one, str) for one in tables):
        raise ConfigError(f"the provider {source!r} is broken: its tables are not a list of names")
    if table not in tables:
        served = clean(", ".join(tables), settings.env)
        _wrong_use(f"{source} does not serve the table {table}; it serves {served}")
    return entry


class _Progress:
    """Counts the days on one line of a terminal; in a script it writes nothing."""

    def __init__(self) -> None:
        self._open = False

    def __call__(self, done: int, total: int) -> None:
        if sys.stderr is not None and sys.stderr.isatty():
            typer.echo(f"\r{done} of {total} days", nl=False, err=True)
            self._open = True

    def end(self) -> None:
        """End the line, if there is one, before something else is written."""
        if self._open:
            typer.echo(err=True)
            self._open = False


def _begins(store: Store, venue: str, report: FetchReport, start: datetime) -> dict[str, datetime]:
    """By scope, the day of the first trade, when it is not the first day and the venue had nothing before it.

    Nothing means that every stretch from ``start`` on is an empty gap or done without a row, and that no row is on
    record before that day. The count of a window stands on its first stretch, so a later one of 0 rows proves nothing
    alone; a piece without a count is not known.
    """
    found = {}
    gaps, marks = Coverage(store).gaps(OPTION_TRADES, since=start), store.read("coverage", venue=venue)
    empty = gaps[(gaps["venue"] == venue) & (gaps["reason"] == "empty")]
    done = marks[(marks["item"] == OPTION_TRADES) & (marks["state"] == "done")]
    for scope, stamp in report.first_rows.items():
        day = stamp.replace(hour=0, minute=0, second=0, microsecond=0)
        before = done[(done["scope"] == scope) & (done["start"] < day)]
        nothing = pd.concat([empty[empty["scope"] == scope], before[before["rows"].eq(0).fillna(False)]])
        if (
            start < day
            and not before["rows"].gt(0).any()
            and not subtract((start, day), zip(nothing["start"], nothing["end"], strict=True))
        ):
            found[scope] = day
    return found


def _show_estimate(found: Estimate, settings: Settings) -> None:
    keys = settings.table("recorder")
    # Rounded to the careful side: never less needed, and never more free, than it is.
    needed, free = -(-found.bytes_expected // 10**8) / 10, found.bytes_free_after // 10**8 / 10
    _ui.info(
        f"this download needs about {needed:,} GB; {free:,} GB would stay free, and at least "
        f"{keys['min_free_gb']} GB must ([recorder] min_free_gb)"
    )
    _ui.info(
        f"measured on the oldest {keys['estimate_days']} days that were loaded whole and have data: a scope whose data "
        "begins later is not in it. The free space is looked at again before each day"
    )


def _show_plan(plan: Mapping[str, tuple[int, Sequence[Interval]]], refusal: str, command: str, as_json: bool) -> None:
    """Show what a run would ask for, by scope: how many days, and the stretches."""
    if as_json:
        scopes = {
            scope: {"days": days, "missing": [{"start": _iso(low), "end": _iso(high)} for low, high in stretches]}
            for scope, (days, stretches) in plan.items()
        }
        print_json({"scopes": scopes, "to_do": refusal or None, "command": command})
        return
    rows = [(scope, _iso(low), _iso(high)) for scope, (_, stretches) in plan.items() for low, high in stretches]
    _ui.show(_ui.table(pd.DataFrame(rows, columns=["scope", "missing from", "to"])))
    for scope, (days, _) in plan.items():
        _ui.info(f"{scope}: {days} days are missing, whole or in part")
    _ui.info("nothing was asked for")
    if refusal:
        _ui.warn(f"still to be done: {refusal}")
    _ui.info(f"to load them: {command}")


def _show_report(
    report: FetchReport,
    seen: Sequence[Estimate],
    begins: Mapping[str, datetime],
    command: str,
    env: Env,
    as_json: bool,
) -> None:
    if as_json:
        document: dict[str, Any] = asdict(report)
        document["gaps"] = [
            {
                "start": _iso(gap.start),
                "end": _iso(gap.end),
                "reason": clean(gap.reason, env),
                "detail": clean(gap.detail, env),
            }
            for gap in report.gaps
        ]
        document["failed_days"] = {scope: [*map(_day, ends)] for scope, ends in report.failed_days.items()}
        document["first_rows"] = {scope: _iso(stamp) for scope, stamp in report.first_rows.items()}
        document["data_begins"] = {scope: _day(day) for scope, day in begins.items()}
        document["estimate"] = asdict(seen[0]) if seen else None
        document["continue"] = command if report.days_left else None
        print_json(document)
        return
    _ui.info(f"stored: {report.rows} rows, {report.bytes} bytes")
    _ui.info(f"days: {report.days_done} asked, {report.days_left} left; a day counts once for each scope")
    for scope, day in begins.items():
        _ui.info(f"{scope}: the data begins on {_day(day)}; the venue gave no trade before it")
    if report.gaps:
        _ui.warn(f"gaps: {len(report.gaps)}; `crypto-quant data gaps` lists them, those that touch as one")
    if report.stopped:
        scope, (low, high) = next(iter(report.failed_days.items()), ("", (None, None)))
        _ui.problem(_STOPPED[report.stopped].format(scope=scope, first=_day(low), last=_day(high)))
    if report.days_left:
        _ui.info(f"to go on: {command}")


def _is_stored(provider: str, venues: set[str]) -> bool | None:
    """Whether the store holds rows of a provider; None when a plugin may give its venue another name."""
    return provider in venues or (False if provider in registry._BUILT_IN else None)


def _iso(stamp: datetime | None) -> str | None:
    return None if stamp is None else stamp.isoformat()


def _day(stamp: datetime | None) -> str:
    return "" if stamp is None else str(stamp.date())
