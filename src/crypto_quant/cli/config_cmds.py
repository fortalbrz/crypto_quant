"""``crypto-quant init``, ``config`` and ``doctor``: write the file, show it, repair it, check the machine (private)."""

from __future__ import annotations

import difflib
import json
import os
import sys
import tomllib
from collections.abc import Callable, Iterable
from dataclasses import asdict, replace
from pathlib import Path
from typing import Annotated, Any, cast

import pandas as pd
import typer

from crypto_quant import _ui
from crypto_quant.cli._app import ConfigOption, JsonOption, app, guard, interactive, print_json
from crypto_quant.config.doctor import (
    Finding,
    Repair,
    check_free,
    check_machine,
    create_file,
    read_bytes,
    repair,
    write_with_backup,
)
from crypto_quant.config.loader import (
    ConfigInvalidError,
    _with_plugins,
    load_settings,
    locate,
    profile_text,
    read_document,
    target,
)
from crypto_quant.config.reference import _keys, bounds, differences, plain
from crypto_quant.config.schema import SCHEMA, Issue, split_path, validate
from crypto_quant.config.wizard import (
    Answers,
    build_config,
    default_answers,
    env_template,
    extras_for,
    problem_with,
    unusable_names,
)
from crypto_quant.errors import ConfigError, ConfigMissingError
from crypto_quant.models import SystemClock
from crypto_quant.providers.binance import BinanceProvider
from crypto_quant.providers.deribit import DeribitProvider
from crypto_quant.providers.registry import schema_for

FIRST_QUESTION = "What do you want to do (study, paper or live)"
SAME_FILE = 'study and paper write the same file in this version: mode = "paper".'
LIVE_EXPLAINED = (
    "live sends real orders with real money, and this version cannot send any order. Choose study or paper."
)
DEMO_EXPLAINED = (
    "demo sends orders to the test system of an exchange, and this version cannot send any order. "
    "Choose study or paper."
)

config_app = typer.Typer(help="Look at the configuration.", no_args_is_help=True)
app.add_typer(config_app, name="config")


@app.command()
def init(
    config: ConfigOption = None,
    defaults: Annotated[bool, typer.Option("--defaults", help="Write the shipped profile and ask nothing.")] = False,
) -> None:
    """Write a first configuration file. It asks before it writes and never overwrites."""
    with guard():
        source = target(config, os.environ, Path.cwd())
        _write_config(source, ask=not defaults)
    option = "" if config is None else f' --config "{source}"'
    _ui.info(f"next: crypto-quant doctor{option}")


@config_app.command()
def show(config: ConfigOption = None, as_json: JsonOption = False) -> None:
    """Show the values of your configuration file and the bounds of each."""
    with guard():
        settings = load_settings(_located(config, may_offer=not as_json))
    if as_json:
        print_json({"source": str(settings.source), "values": plain(settings.values)})
        return
    bound = {parts: bounds(key) for parts, key in _keys(schema_for(settings.values))}
    found = differences(settings.values, {})
    rows = [(path, _literal(value), bound.get(split_path(path), "")) for path, value, _ in found]
    _ui.info(f"file: {settings.source}")
    _ui.show(_ui.table(pd.DataFrame(rows, columns=["key", "value", "bound"])))


@config_app.command()
def diff(config: ConfigOption = None, as_json: JsonOption = False) -> None:
    """Show where your configuration differs from the shipped profile."""
    with guard():
        settings = load_settings(_located(config, may_offer=not as_json))
        found = differences(settings.values, tomllib.loads(profile_text()))
    if as_json:
        print_json([{"key": path, "yours": yours, "shipped": shipped} for path, yours, shipped in found])
    elif not found:
        _ui.info("no differences from the shipped profile")
    else:
        rows = [(path, _literal(yours), _literal(shipped)) for path, yours, shipped in found]
        _ui.show(_ui.table(pd.DataFrame(rows, columns=["key", "yours", "shipped"])))


@config_app.command()
def profile() -> None:
    """Print the shipped profile, which holds the defaults."""
    with guard():
        typer.echo(profile_text(), nl=False)


@app.command()
def doctor(
    config: ConfigOption = None,
    check: Annotated[
        bool,
        typer.Option("--check", help="Change nothing; exit code 3 for a wrong file, 1 for a problem of the machine."),
    ] = False,
    as_json: Annotated[bool, typer.Option("--json", help="Like --check, as one JSON document.")] = False,
) -> None:
    """Repair the configuration file and check the machine. It shows the changes and asks before it writes."""
    with guard():
        source = _located(config, may_offer=not (check or as_json))
        if as_json:
            _report_json(source)
            return
        try:
            _repair_file(source, check=check)
        except (typer.Exit, ConfigError):  # the file stays wrong
            _ui.info("the checks of the machine are skipped: they need a valid file")
            raise
        _report_machine(check_machine(load_settings(source)))


def _located(config: Path | None, *, may_offer: bool) -> Path:
    """Find the configuration file; in a terminal, offer to write a missing one with ``init``."""
    try:
        return locate(config, os.environ, Path.cwd())
    except ConfigMissingError as error:
        missing = error
    source = target(config, os.environ, Path.cwd())
    if not (may_offer and interactive()) or os.path.lexists(source):
        raise missing
    try:
        agreed = _confirm(f"There is no file {source}. Run `init` to write it now?")
    except typer.Abort:  # the input has ended: the null device of Windows passes for a terminal
        typer.echo()
        agreed = False
    if not agreed:
        raise missing
    _write_config(source, ask=True)
    return source


def _write_config(source: Path, *, ask: bool) -> None:
    """Do what ``init`` does for one file: ask, show, confirm and write."""
    check_free(source)  # before the first question
    _ui.info(f"file: {source}")
    env = source.parent / ".env"
    try:
        answers = _ask_answers() if ask else default_answers()
        text = build_config(answers)
        _name_terms(text)
        for path in unusable_names(text):
            _ui.warn(f"{path} cannot be the name of a variable; write the name there, never the key itself.")
        template = env_template(text)
        if ask:
            _ui.info("the file:")
            typer.echo(text, nl=False)
            if not _confirm("Write this file?"):
                _ui.problem("nothing was written")
                raise typer.Exit(1)
        with_env = (
            ask
            and bool(template)
            and not os.path.lexists(env)
            and _confirm(f"The file names variables. Create {env} with empty names?")
        )
    except typer.Abort:  # the input has ended, or Ctrl+C
        typer.echo()
        _ui.problem("nothing was written")
        raise typer.Exit(1) from None
    create_file(source, text.encode("utf-8"))
    _ui.ok(f"written: {source}")
    if with_env:
        create_file(env, template.encode("utf-8"), 0o600)
        _ui.ok(f"written: {env}; type the values yourself")
    for extra in extras_for(answers):
        _ui.info(f"this setup needs the extra {extra}: in the source checkout, run `uv sync --inexact --extra {extra}`")


def _name_terms(text: str) -> None:
    """Show the terms of Binance when the file switches it on, as using it counts as agreement (design 7.2).

    Show those of Deribit while they are not accepted: only the user writes the date.
    """
    tables = tomllib.loads(text).get("providers", {})
    if tables.get("binance", {}).get("enabled"):
        _ui.info("Binance is on in this file. Using its data means accepting its terms; read them:")
        for licence in BinanceProvider.licences.values():
            _ui.info(f"  {licence.terms_url}")
    if "deribit" in tables and not tables["deribit"].get("accept_terms"):
        _ui.info("Deribit is off. To use it, read its terms and type the date in [providers.deribit] yourself:")
        _ui.info(f"  {DeribitProvider.licences['rest'].terms_url}")


def _ask_answers() -> Answers:
    """Ask for each choice until the schema accepts it."""
    defaults = default_answers()
    _ui.info(SAME_FILE)
    while (goal := _answer(FIRST_QUESTION, defaults.goal).lower()) not in {"study", "paper"}:
        _ui.warn({"live": LIVE_EXPLAINED, "demo": DEMO_EXPLAINED}.get(goal, "write study or paper."))
    answers = replace(defaults, goal=cast("Any", goal))
    store = answers.store
    answers = _ask_key("paths.store", store, lambda typed: replace(answers, store=_unquoted(typed) or store))
    answers = _ask_key("compute.device", answers.device, lambda typed: replace(answers, device=cast("Any", typed)))
    return _ask_key("compute.n_jobs", str(answers.n_jobs), lambda typed: replace(answers, n_jobs=_number(typed)))


def _ask_key(path: str, default: str, change: Callable[[str], Answers]) -> Answers:
    question = dict(_keys(SCHEMA))[split_path(path)].doc
    while True:
        answers = change(_answer(question, default))
        problem = problem_with(answers, path)
        if problem is None:
            return answers
        _ui.warn(problem)


def _require_input() -> None:
    """Treat a closed standard input as an ended one; asking would raise ``RuntimeError``."""
    if sys.stdin is None:
        raise typer.Abort


def _confirm(question: str) -> bool:
    _require_input()
    return typer.confirm(question, default=False)


def _unquoted(typed: str) -> str:
    """Take off the pair of quotes around a pasted path, as "Copy as path" of Windows gives it."""
    if len(typed) > 1 and typed[0] == typed[-1] and typed[0] in {'"', "'"}:
        return typed[1:-1].strip()
    return typed


def _answer(question: str, default: str) -> str:
    _require_input()
    return typer.prompt(question, default=default).strip() or default


def _number(typed: str) -> int:
    """Read a whole number; 0, which the schema refuses, for anything else."""
    try:
        return int(typed)
    except ValueError:  # not a number, or one of more than 4300 digits
        return 0


def _repair_file(source: Path, *, check: bool) -> None:
    """Repair the file as far as the user agrees; return only when it is valid, else leave with exit code 3."""
    before = read_bytes(source)  # read first: a later change of the file is then noticed
    _ui.info(f"file: {source}")
    try:
        text, data = read_document(source)
    except ConfigInvalidError as error:
        _print_issues("doctor cannot repair a file that is not valid TOML; correct it yourself:", error.issues)
        raise typer.Exit(3) from None
    schema = _with_plugins(data, SCHEMA)[0]
    wrong = validate(data, text, schema)  # an offered table alone does not make a file wrong
    result = repair(text, schema, profile_text())
    if not result.changes and not result.left:
        _ui.ok("nothing to repair")
        return
    _print_proposal(result, wrong)
    if check or not interactive():
        if result.changes and not check:
            _ui.warn("no terminal to ask: nothing was written")
        agreed = False
    else:
        agreed = bool(result.changes) and _agreed(source, text, result.text)
    if not agreed:
        if wrong:
            raise typer.Exit(3)
        return
    if read_bytes(source) != before:
        _ui.error(f"{source} changed while doctor was asking: nothing was written. Run doctor again.")
        raise typer.Exit(3)
    backup = write_with_backup(source, result.text, SystemClock().now())
    _ui.ok(f"written; the old file is {backup}")
    if sys.platform == "win32":
        _ui.info("the file and its backup take the access rights of the folder, not those of the old file")
    if result.left:
        _print_issues("still wrong in the new file:", result.left)
        raise typer.Exit(3)


def _report_machine(findings: tuple[Finding, ...]) -> None:
    """List what the checks of the machine found; exit code 1 for a problem."""
    say = {"ok": _ui.ok, "warn": _ui.warn, "problem": _ui.problem}
    _ui.info("checks of the machine:")
    for finding in findings:
        say[finding.status](f"  {finding.status:<7}  {finding.name}: {finding.detail}")
    if any(finding.status == "problem" for finding in findings):
        raise typer.Exit(1)


def _report_json(source: Path) -> None:
    """Print the issues of the file or, when it has none, the findings; change nothing and ask nothing."""
    issues: tuple[Issue, ...] = ()
    findings: tuple[Finding, ...] = ()
    try:
        settings = load_settings(source)
    except ConfigInvalidError as error:
        issues = error.issues
    else:
        findings = check_machine(settings)
    print_json({"issues": [asdict(issue) for issue in issues], "findings": [asdict(found) for found in findings]})
    if issues:
        raise typer.Exit(3)
    if any(finding.status == "problem" for finding in findings):
        raise typer.Exit(1)


def _print_proposal(result: Repair, issues: tuple[Issue, ...]) -> None:
    """List the changes and what is left, with the line numbers of the file as it is."""
    if result.changes:
        _ui.info("doctor can repair:")
        for change in result.changes:
            _ui.info(f"  line {change.line}: {change.what}" if change.line else f"  {change.what}")
    if result.left:
        lines = {(issue.code, issue.path): issue.line for issue in issues}
        left = (replace(issue, line=lines.get((issue.code, issue.path))) for issue in result.left)
        _print_issues("you have to decide:", left)


def _print_issues(title: str, issues: Iterable[Issue]) -> None:
    _ui.info(title)
    for issue in issues:
        _ui.info(f"  line {issue.line}: {issue.message}" if issue.line else f"  {issue.message}")


def _agreed(source: Path, old: str, new: str) -> bool:
    """Show the difference and ask; no answer is a no."""
    for line in difflib.unified_diff(old.splitlines(), new.splitlines(), str(source), "repaired", lineterm=""):
        typer.echo(line)
    try:
        agreed = typer.confirm("Write these changes?", default=False)
    except typer.Abort:  # the input has ended, or Ctrl+C: the null device of Windows passes for a terminal
        typer.echo()
        _ui.problem("no answer: nothing was written")
        return False
    if not agreed:
        _ui.problem("nothing was written")
    return agreed


def _literal(value: Any) -> str:
    """Write a value as the file would; None is a key that this side does not have."""
    return "(absent)" if value is None else json.dumps(value, ensure_ascii=False)
