"""Providers by name, built only when the user allows it (design 5.2 and 7.1).

A third party adds one without a change to the package: an entry point of the group ``crypto_quant.providers`` that
gives a ``ProviderEntry``. A plugin is code that runs on the user's machine.
"""

from __future__ import annotations

import logging
from collections.abc import Callable, Mapping, Set as AbstractSet
from dataclasses import dataclass, replace
from datetime import UTC, date, datetime, timedelta
from importlib.metadata import entry_points
from types import MappingProxyType
from typing import Any, cast

from crypto_quant._redact import clean
from crypto_quant.config.loader import Settings
from crypto_quant.config.schema import SCHEMA, Key, Schema, _is_past_date, join_path
from crypto_quant.config.secrets import Env
from crypto_quant.errors import ConfigError, ProviderDisabledError
from crypto_quant.instruments import Specs
from crypto_quant.licence import Licence
from crypto_quant.models import SystemClock
from crypto_quant.providers._http import Http
from crypto_quant.providers.base import HttpLimits, InstrumentSource, Probe, Source
from crypto_quant.providers.binance import SPOT_PER_SECOND, BinanceProvider
from crypto_quant.providers.deribit import PER_SECOND as DERIBIT_PER_SECOND, DeribitProvider
from crypto_quant.providers.synthetic import SyntheticProvider, World

__all__ = [
    "ProviderEntry",
    "all_licences",
    "build",
    "providers",
    "schema_for",
]

logger = logging.getLogger(__name__)

_GROUP = "crypto_quant.providers"
_USER_ONLY = "Only you may accept terms: read them and type the date yourself."
_KINDS = ("str", "int", "float", "bool", "date", "list[str]")  # what Key.kind may be
_UNSET = ("never", "paper")  # and Key.unset


@dataclass(frozen=True)
class ProviderEntry:
    """What the registry knows of a provider without building it."""

    factory: Callable[[Mapping[str, Any], Env, HttpLimits], Source]  # its TOML table, the environment and [http]
    licences: Mapping[str, Licence]
    needs_terms: bool
    tables: tuple[str, ...]  # the tables of the store that it fills
    keys: Mapping[str, Key]  # what [providers.<name>] may hold; empty: it needs no table
    probe: Callable[[Source], Probe]  # what the contract suite asks for
    network: bool = True


@dataclass(frozen=True)
class _At:
    """A clock that stands still."""

    instant: datetime

    def now(self) -> datetime:
        return self.instant


def _synthetic(table: Mapping[str, Any], env: Env, limits: HttpLimits) -> Source:  # ruff: ignore[unused-function-parameter] - it has no key, no secret and no network
    """The synthetic market as of the end of its day 80, so that it says the same on every day."""
    world = World(20260101)
    return SyntheticProvider(world, _At(world.start + timedelta(days=81)))


def _synthetic_probe(source: Source) -> Probe:
    """Days 8 to 12 of the perpetual of AAA; they hold the outage."""
    frame = cast("InstrumentSource", source).instruments().frame
    start = datetime(2024, 1, 9, tzinfo=UTC)  # day 8 of a world that starts on the default day
    spec = Specs(frame).at("synthetic:perp:AAAUSDX", start).spec
    hour = timedelta(hours=1)
    return Probe(start, start + timedelta(days=4), "1h", spec, "AAA", "USDX-USD", hour)


def _binance(table: Mapping[str, Any], env: Env, limits: HttpLimits) -> Source:  # ruff: ignore[unused-function-parameter] - public data: no key and no secret
    """A client for each of the two hosts; the date on which the terms were read stands for their version."""
    version = BinanceProvider.licences["rest"].read_on.isoformat()
    clock = SystemClock()
    spot = Http(clock, limits, venue_per_second=SPOT_PER_SECOND, terms_version=version)
    return BinanceProvider(spot, Http(clock, limits, terms_version=version))


def _binance_probe(source: Source) -> Probe:  # ruff: ignore[unused-function-parameter] - it has snapshots only
    """The day before now; the provider has snapshots only, which have no window."""
    now = SystemClock().now()
    return Probe(now - timedelta(days=1), now, "1h", None, None, None, None)


def _deribit(table: Mapping[str, Any], env: Env, limits: HttpLimits) -> Source:  # ruff: ignore[unused-function-parameter] - public data: no key and no secret
    """A client for each of the two hosts; the date on which the user accepted the terms stands for their version."""
    clock = SystemClock()
    www, history = (
        Http(clock, limits, venue_per_second=DERIBIT_PER_SECOND, terms_version=table["accept_terms"]) for _ in range(2)
    )
    return DeribitProvider(www, history)


def _deribit_probe(source: Source) -> Probe:  # ruff: ignore[unused-function-parameter] - the window is by the clock
    """The last 12 hours of the options of BTC, which the main host keeps."""
    now = SystemClock().now()
    return Probe(now - timedelta(hours=12), now, "1h", None, "BTC", None, None)


_BUILT_IN: Mapping[str, ProviderEntry] = MappingProxyType(
    {
        "synthetic": ProviderEntry(
            _synthetic,
            SyntheticProvider.licences,
            needs_terms=False,
            tables=(
                "instruments",
                "bars",
                "funding",
                "open_interest",
                "option_quotes",
                "trades",
                "series",
                "venue_status",
            ),
            keys=MappingProxyType({}),
            probe=_synthetic_probe,
            network=False,
        ),
        "binance": ProviderEntry(
            _binance,
            BinanceProvider.licences,
            needs_terms=False,
            tables=("instruments", "venue_status"),
            keys=cast("Mapping[str, Key]", SCHEMA.named["providers"]["binance"]),
            probe=_binance_probe,
        ),
        "deribit": ProviderEntry(
            _deribit,
            DeribitProvider.licences,
            needs_terms=True,
            tables=("option_quotes", "trades"),
            keys=cast("Mapping[str, Key]", SCHEMA.named["providers"]["deribit"]),
            probe=_deribit_probe,
        ),
    }
)


def _plugins(
    wanted: AbstractSet[str] | None = None, failed: dict[str, str] | None = None, env: Env | None = None
) -> dict[str, ProviderEntry]:
    """The entries of the installed plugins; with ``wanted``, only the code of these names is loaded.

    Why a plugin gives no entry goes to ``failed``, by name, for a caller that says it itself; without it, to the log.
    In the log it holds no secret of a URL and, with ``env``, none of its values; in ``failed`` it is as raised, for
    the caller to pass through ``clean``.
    """
    found: dict[str, ProviderEntry] = {}
    for point in entry_points(group=_GROUP):
        name = point.name
        if wanted is not None and name not in wanted:
            continue
        if name in _BUILT_IN or name in found or name == "*":  # "*" means any name in a schema
            logger.warning("plugin %r is skipped: the name is taken", name)
            continue
        try:
            entry = point.load()
        except (Exception, SystemExit) as error:  # whatever the code of somebody else raises, also an exit
            why = f"it cannot be loaded: {type(error).__name__}: {error}"
        else:
            if isinstance(entry, ProviderEntry):
                found[name] = entry
                continue
            why = "it gives no ProviderEntry"
        if failed is None:
            logger.warning("plugin %r is skipped: %s", name, clean(why, env))
        else:
            failed[name] = why
    return found


def providers() -> Mapping[str, ProviderEntry]:
    """The built-in providers and those of the installed plugins, by name.

    A plugin that cannot be loaded, gives no ``ProviderEntry`` or takes a name that is taken is skipped with a warning.
    """
    return MappingProxyType({**_BUILT_IN, **_plugins()})


def _is_bound(value: object) -> bool:
    return value is None or (isinstance(value, (int, float)) and not isinstance(value, bool))


def _is_key(name: object, key: object) -> bool:
    """Whether the check of a file, and ``doctor``, can work with a key that a plugin declares."""
    return (
        isinstance(name, str)
        and isinstance(key, Key)
        and key.kind in _KINDS
        and isinstance(key.doc, str)
        and isinstance(key.choices, tuple)
        and all(isinstance(choice, (str, int)) for choice in key.choices)
        and _is_bound(key.minimum)
        and _is_bound(key.maximum)
        and key.unset in _UNSET
    )


def _needs_table(name: str, entry: ProviderEntry) -> bool:
    """Whether the user has to allow the provider in the file; keys that do not let them are a ``ConfigError``."""
    keys = entry.keys
    if isinstance(keys, Mapping) and all(_is_key(key, value) for key, value in keys.items()):
        if not (entry.network or entry.needs_terms or keys):
            return False
        wanted = {"enabled": "bool"}
        if entry.needs_terms or "accept_terms" in keys:
            wanted["accept_terms"] = "date"
        found = [(keys.get(key), kind) for key, kind in wanted.items()]
        # Choices would replace the check of a date by the check against them.
        if all(key is not None and key.kind == kind and key.protected and not key.choices for key, kind in found):
            return True
    raise ConfigError(
        f"the provider {name!r} is broken: its keys must be Key values named by texts, with enabled (bool) and, "
        "when it has terms, accept_terms (date), both protected and without choices. Report this to its author."
    )


def schema_for(data: Mapping[str, Any], schema: Schema = SCHEMA) -> Schema:
    """Add to a schema the tables ``[providers.<name>]`` of the plugins that a file names.

    Args:
        data: The parsed file, of any shape.
        schema: What the file may contain without plugins. It is not changed.

    Returns:
        The schema; the same one when the file has no table ``providers``. A plugin that cannot be used (it cannot be
        loaded, gives no ``ProviderEntry`` or has keys that do not let the user allow it) has None for its keys: its
        table is not checked, and ``build`` refuses it.
    """
    return _schema_and_unusable(data, schema)[0]


def _schema_and_unusable(data: Mapping[str, Any], schema: Schema) -> tuple[Schema, Mapping[str, str]]:
    """``schema_for``, and why each plugin of the file that cannot be used cannot be."""
    tables = data.get("providers")
    if not isinstance(tables, Mapping):
        return schema, {}
    known = schema.named.get("providers", {})
    unusable: dict[str, str] = {}
    added = {}
    for name, entry in _plugins(set(tables) - set(known), unusable).items():
        try:
            if _needs_table(name, entry):
                added[name] = entry.keys
        except Exception as error:  # keys of somebody else may hold anything
            unusable[name] = str(error)
    added |= dict.fromkeys(unusable)
    # The group is there even without a plugin, so that a wrong name is reported as providers.<name>.
    return replace(schema, named={**schema.named, "providers": {**known, **added}}), unusable


def all_licences() -> Mapping[str, Licence]:
    """The licence of every source of every provider, by ``"provider:family"``."""
    return MappingProxyType(
        {
            source: licence
            for name, entry in providers().items()
            for source, licence in _licences_of(name, entry).items()
        }
    )


def _licences_of(name: str, entry: ProviderEntry) -> dict[str, Licence]:
    """The licences of one entry, by ``"provider:family"``; what is no licence is left out."""
    if not isinstance(entry.licences, Mapping):
        return {}
    return {f"{name}:{family}": found for family, found in entry.licences.items() if isinstance(found, Licence)}


@dataclass(frozen=True)
class _Standing:
    """What the file of the user says about a provider."""

    enabled: bool
    terms: str  # "not needed", "accepted" or "not accepted"
    refusal: str  # why it may not be built; empty: it may
    table: Mapping[str, Any]


def _standing(name: str, entry: ProviderEntry, settings: Settings, today: date) -> _Standing:
    """Whether the user allows a provider; the one place that knows the rules. Broken keys are a ``ConfigError``."""
    if not _needs_table(name, entry):
        return _Standing(True, "not needed", "", MappingProxyType({}))
    tables = settings.values.get("providers")
    table = tables.get(name) if isinstance(tables, Mapping) else None  # not Settings.table: a name may hold a dot
    path = f"[{join_path(('providers', name))}]"
    terms = 'accept_terms = "YYYY-MM-DD", the day on which you read and accepted its terms'
    present = isinstance(table, Mapping)
    table = table if isinstance(table, Mapping) else MappingProxyType({})
    enabled = table.get("enabled") is True
    accepted = table.get("accept_terms")  # checked here too: settings can be made without a file
    state = "not needed"
    if entry.needs_terms:
        state = "accepted" if isinstance(accepted, str) and _is_past_date(accepted, today) else "not accepted"
    if not present:
        write = f"enabled = true and {terms}" if entry.needs_terms else "enabled = true"
        refusal = f"{name} is not allowed: add the table {path} to {settings.source} with {write}. {_USER_ONLY}"
    elif not enabled:
        refusal = f"{name} is off: write enabled = true in {path} of {settings.source}. {_USER_ONLY}"
    elif state == "not accepted":
        refusal = f"{name} has terms that are not accepted: write {terms}, in {path} of {settings.source}. {_USER_ONLY}"
    else:
        refusal = ""
    return _Standing(enabled, state, refusal, table)


def _installed_names() -> set[str]:
    """The names of the built-in providers and of the plugins, without loading the code of a plugin."""
    return {*_BUILT_IN, *(point.name for point in entry_points(group=_GROUP) if point.name != "*")}


def build(
    name: str, settings: Settings, entries: Mapping[str, ProviderEntry] | None = None, *, today: date | None = None
) -> Source:
    """Make a provider by name, when the user allows it.

    A provider that uses the network or has keys needs the table ``[providers.<name>]`` with ``enabled = true`` and,
    when it has terms, the date in ``accept_terms``. Then each of its licences is checked.

    Args:
        name: The name of the provider.
        settings: The checked configuration.
        entries: The providers to choose from; None: the built-in ones and the plugins. Only the code of the plugin
            named ``name`` is then loaded.
        today: The latest day that ``accept_terms`` may hold; None means the local date of today, as for a file.

    Returns:
        What the factory of the entry makes.

    Raises:
        ConfigError: An unknown name, a plugin whose table was not checked when the settings were loaded, keys that
            do not let the user allow the provider, or no licence; its subclass
            ``ProviderDisabledError`` when the file does not allow the provider.
    """
    if (why := dict(settings.unchecked).get(name)) is not None:
        raise ConfigError(f"the provider {name!r} cannot be used, and its table was not checked: {why}")
    if entries is None:
        entry = _BUILT_IN.get(name) or _plugins({name}, env=settings.env).get(name)
    else:
        entry = entries.get(name)
    if entry is None:
        known = sorted({*(_installed_names() if entries is None else entries)} - {name})
        raise ConfigError(f"there is no provider {name!r}; known: {', '.join(known) or 'none'}.")
    table = _table_for_factory(name, entry, settings, today or date.today())
    return entry.factory(table, settings.env, HttpLimits.of(settings.table("http")))


def _table_for_factory(name: str, entry: ProviderEntry, settings: Settings, today: date) -> Mapping[str, Any]:
    """The table that the factory of a provider gets; a refusal of ``build`` that comes before the factory is raised."""
    standing = _standing(name, entry, settings, today)
    if standing.refusal:
        raise ProviderDisabledError(standing.refusal)
    licences = entry.licences
    if not (
        isinstance(licences, Mapping) and licences and all(isinstance(item, Licence) for item in licences.values())
    ):
        raise ConfigError(f"the provider {name!r} has no licence for each of its sources, so it cannot be used.")
    return standing.table
