"""``crypto-quant config`` and ``doctor``: show the file, compare it, repair it, check the machine (private)."""

from __future__ import annotations

import difflib
import json
import os
import sys
import tomllib
from collections.abc import Iterable
from dataclasses import asdict, replace
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated, Any

import pandas as pd
import typer

from crypto_quant import _ui
from crypto_quant.cli._app import ConfigOption, app, guard, interactive
from crypto_quant.config.doctor import Finding, Repair, check_machine, read_bytes, repair, write_with_backup
from crypto_quant.config.loader import ConfigInvalidError, load_settings, locate, profile_text, read_document
from crypto_quant.config.reference import differences, plain
from crypto_quant.config.schema import SCHEMA, Issue, validate
from crypto_quant.errors import ConfigError

config_app = typer.Typer(help="Look at the configuration.", no_args_is_help=True)
app.add_typer(config_app, name="config")

JsonOption = Annotated[bool, typer.Option("--json", help="Print one JSON document.")]


@config_app.command()
def show(config: ConfigOption = None, as_json: JsonOption = False) -> None:
    """Show the values of your configuration file."""
    with guard():
        settings = load_settings(config)
    if as_json:
        _print_json({"source": str(settings.source), "values": plain(settings.values)})
        return
    rows = [(path, _literal(value)) for path, value, _ in differences(settings.values, {})]
    _ui.info(f"file: {settings.source}")
    _ui.show(_ui.table(pd.DataFrame(rows, columns=["key", "value"])))


@config_app.command()
def diff(config: ConfigOption = None, as_json: JsonOption = False) -> None:
    """Show where your configuration differs from the shipped profile."""
    with guard():
        settings = load_settings(config)
        found = differences(settings.values, tomllib.loads(profile_text()))
    if as_json:
        _print_json([{"key": path, "yours": yours, "shipped": shipped} for path, yours, shipped in found])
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
        source = locate(config, os.environ, Path.cwd())
        if as_json:
            _report_json(source)
            return
        try:
            _repair_file(source, check=check)
        except (typer.Exit, ConfigError):  # the file stays wrong
            _ui.info("the checks of the machine are skipped: they need a valid file")
            raise
        _report_machine(check_machine(load_settings(source)))


def _repair_file(source: Path, *, check: bool) -> None:
    """Repair the file as far as the user agrees; return only when it is valid, else leave with exit code 3."""
    before = read_bytes(source)  # read first: a later change of the file is then noticed
    _ui.info(f"file: {source}")
    try:
        text, data = read_document(source)
    except ConfigInvalidError as error:
        _print_issues("doctor cannot repair a file that is not valid TOML; correct it yourself:", error.issues)
        raise typer.Exit(3) from None
    result = repair(text, SCHEMA, profile_text())
    if not result.changes and not result.left:
        _ui.ok("nothing to repair")
        return
    _print_proposal(result, validate(data, text))
    if check or not interactive():
        if result.changes and not check:
            _ui.warn("no terminal to ask: nothing was written")
        raise typer.Exit(3)
    if not result.changes or not _agreed(source, text, result.text):
        raise typer.Exit(3)
    if read_bytes(source) != before:
        _ui.error(f"{source} changed while doctor was asking: nothing was written. Run doctor again.")
        raise typer.Exit(3)
    backup = write_with_backup(source, result.text, datetime.now(UTC))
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
    _print_json({"issues": [asdict(issue) for issue in issues], "findings": [asdict(found) for found in findings]})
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


def _print_json(document: Any) -> None:
    typer.echo(json.dumps(document, indent=2))  # plain ASCII, so that every pipe can hold it


def _literal(value: Any) -> str:
    """Write a value as the file would; None is a key that this side does not have."""
    return "(absent)" if value is None else json.dumps(value, ensure_ascii=False)
