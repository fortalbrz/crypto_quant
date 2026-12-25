"""The examples of the guides are real: output and exit codes of the commands, options, copies and signatures."""

from __future__ import annotations

import ast
import inspect
import json
import os
import re
import subprocess
import sys
from collections.abc import Iterator
from typing import Any, NamedTuple

import pytest
import typer.main

from crypto_quant.cli import config_cmds
from crypto_quant.cli._app import app
from crypto_quant.config.loader import profile_text
from tests.conftest import run
from tests.tape import ALLOWED, D0, DAY, GB, HOUR, Tape, failure, serve
from tests.test_docs import blocks, command_paths, headed, public_modules, read, works_today

CLI, START = "docs/cli.md", "docs/quickstart.md"
SEDE = {"seed =": "sede ="}
N_JOB = {"n_jobs = 1": 'n_job = "4"'}
MISSING = "seed = 20260101\n"


class Example(NamedTuple):
    """One call and the heading under which a guide shows its output."""

    guide: str
    heading: str
    command: str
    code: int
    edits: dict[str, str] | None = {}  # what replaces what in the shipped profile; None: there is no file
    typed: str | None = None  # what the user types in a terminal; None: there is no terminal
    before: str | None = None  # a command that ran before
    free: int = 1000 * GB  # what the disk says it has


FETCH = "data fetch --source deribit --table trades --start 2026-01-05"
EXAMPLES = [
    Example(CLI, "Call the program", "--version", 0, None),
    Example(CLI, "In a terminal and in a script", "config show", 3, None, "n\n"),
    Example(CLI, "init", "init", 0, None, "\n\n\n\ny\n"),
    Example(CLI, "init --defaults", "init --defaults", 0, None),
    Example(CLI, "init --defaults", "init --defaults", 5),
    Example(CLI, "init --defaults", "init --defaults --config nofolder/config.toml", 3, None),
    Example(CLI, "config show", "config show", 0),
    Example(CLI, "config show", "config show --json", 0),
    Example(CLI, "config diff", "config diff", 0, {"data/store": "my-store", "n_jobs = 1": "n_jobs = 2"}),
    Example(CLI, "config diff", "config diff --json", 0, {"data/store": "my-store", "n_jobs = 1": "n_jobs = 2"}),
    Example(CLI, "doctor", "doctor", 0),
    Example(CLI, "doctor", "doctor", 0, SEDE, "y\n"),
    Example(CLI, "doctor --check", "doctor --check", 3, SEDE),
    Example(CLI, "doctor --check", "doctor --check", 1, {'device = "cpu"': 'device = "cuda"'}),
    Example(CLI, "The file is missing", "config show", 3, None),
    Example(CLI, "A misspelled key", "config show", 3, SEDE),
    Example(CLI, "A misspelled key", "doctor --check", 3, {"[compute]": "[compue]"}),
    Example(CLI, "A misspelled key", "config show", 3, {"[compute]": "[compue]"}),
    Example(CLI, "A value of the wrong type", "config show", 3, {"n_jobs = 1": 'n_jobs = "4"'}),
    Example(CLI, "A value that is not allowed", "config diff", 3, {'"cpu" ': '"gpu" ', "n_jobs = 1": "n_jobs = 0"}),
    Example(CLI, "A value that is not allowed", "config show", 3, {'mode = "paper"': 'mode = "live"'}),
    Example(CLI, "A value that is not allowed", "doctor --check", 3, {'mode = "paper"': 'mode = "live"'}),
    Example(
        CLI,
        "An unknown key or table",
        "config show",
        3,
        {MISSING: f'{MISSING}colour = "blue"\n\n[broker]\nname = "x"\n'},
    ),
    Example(CLI, "A missing key", "config show", 3, {MISSING: ""}),
    Example(CLI, "A Windows path in double quotes", "config show", 3, {'"data/store"': r'"D:\data"'}),
    Example(CLI, "A file of another version", "config show", 3, {"config_version = 1": "config_version = 2"}),
    Example(CLI, "providers list", "providers list", 0),
    Example(CLI, "providers list", "providers list --json", 0),
    Example(CLI, "providers test", "providers test synthetic", 0),
    Example(CLI, "providers test", "providers test binanse", 2),
    Example(CLI, "data fetch", f"{FETCH} --dry-run", 0),
    Example(CLI, "data fetch", FETCH, 4, ALLOWED),
    Example(CLI, "data fetch", FETCH, 2, ALLOWED, None, FETCH),
    Example(CLI, "data fetch", FETCH, 5, {**ALLOWED, "estimate_days = 7": "estimate_days = 2"}, None, None, 5 * GB),
    Example(CLI, "data fetch", FETCH, 3),
    Example(CLI, "data status", "data status", 0, ALLOWED, None, FETCH),
    Example(CLI, "data gaps", "data gaps", 0, ALLOWED, None, FETCH),
    Example(CLI, "data gaps", "data gaps --item option_trades --json", 0, ALLOWED, None, FETCH),
    Example(CLI, "data licences", "data licences", 0, ALLOWED, None, FETCH),
    Example(START, "Load the past of the options", FETCH, 4, ALLOWED),
    Example(START, "Load the past of the options", "data status", 0, ALLOWED, None, FETCH),
    Example(START, "Test the data providers", "providers list", 0),
    Example(START, "Step 3: the package", "--version", 0, None),
    Example(START, "Step 1: run `init`", "init --defaults", 0, None),
    Example(START, "Step 4: run `doctor`", "doctor", 0),
    Example(START, "See your settings", "config show", 0),
    Example(START, "See what you changed", "config diff", 0, {"n_jobs = 1": "n_jobs = 4"}),
    Example(START, "Repair a mistake", "doctor --check", 3, N_JOB),
    Example(START, "Repair a mistake", "doctor", 0, N_JOB, "y\n"),
]
# Of a wrong file, `config show` prints these around the messages; the introduction of the section shows them once.
AROUND = ("is not a valid configuration:", "Run `crypto-quant doctor` to repair the file.")


def as_in_a_guide(output: str, folder: str, name: str = "...") -> list[str]:
    """The lines of an output, with what differs from one machine to the next written as the guides write it."""
    escaped = json.dumps(folder + os.sep)[1:-1]  # as a JSON document holds it
    text = output.replace(escaped, f"{name}/").replace(folder + os.sep, f"{name}/")
    # What is said of git and of the disk depends on the machine; the shipped file is shown once, elsewhere.
    known = {line for line in profile_text().splitlines() if line}
    return [masked(line) for line in text.splitlines() if not re.search(r"  (git|disk): ", line) and line not in known]


def masked(line: str) -> str:
    """A line without what depends on the time and on how pyarrow packs a file."""
    line = re.sub(r"bak-\d{8}-\d{6}", "bak-(time)", line.rstrip())
    line = re.sub(r"\d+ bytes", "(size) bytes", line)
    return re.sub(r"^(\| (?:trades|downloads|coverage) .*\|) +\d+ (\| +\d+ \|)$", r"\1 (size) \2", line)


def invented_trades() -> Tape:
    """The source of the guides: one coin begins two days later, and one day of another fails."""
    source = Tape({"ETH_USDC": D0 + 2 * DAY})
    source.answer = lambda scope, start, end: failure(start, end) if (scope, start) == ("BTC_USDC", D0 + DAY) else None
    return source


@pytest.mark.parametrize("example", EXAMPLES, ids=lambda one: f"{one.heading}: {one.command} = {one.code}")
def test_the_output_in_the_guides_is_that_of_the_program(example, tmp_path, monkeypatch):
    guide = works_today(read(example.guide))
    folder = tmp_path / "crypto_quant"  # the name of the checkout in the quickstart
    folder.mkdir()
    monkeypatch.chdir(folder)
    monkeypatch.setitem(sys.modules, "cupy", None)  # as on a machine without the GPU library
    monkeypatch.setattr(config_cmds, "interactive", lambda: example.typed is not None)
    if example.edits is not None:
        text = profile_text()
        for old, new in example.edits.items():
            assert old in text
            text = text.replace(old, new, 1)
        (folder / "config.toml").write_text(text, encoding="utf-8")

    serve(monkeypatch, invented_trades(), D0 + 3 * DAY + 20 * HOUR, [example.free])
    if example.before is not None:
        run(*example.before.split())

    result = run(*example.command.split(), input=example.typed)

    assert result.exit_code == example.code, result.output
    shown = headed(example.heading, guide)
    assert shown
    lines = {masked(line) for line in shown.splitlines()}
    printed = as_in_a_guide(result.output, str(folder), "..." if example.guide == CLI else ".../crypto_quant")
    if example.command.startswith("config") and any(AROUND[0] in line for line in printed):
        assert all(part in headed("Common problems", guide) for part in AROUND)
        printed = [line for line in printed if not any(part in line for part in AROUND)]
    printed = [line for line in printed if line and line != "code that prints"]  # it comes from the invented source
    assert printed
    assert [line for line in printed if line not in lines] == []


def test_the_messages_about_a_variable_and_an_env_file(project, monkeypatch):
    guide = read(CLI)
    (project / ".env").write_bytes("A=1".encode("utf-16"))
    bad = run("config", "show")
    monkeypatch.setenv("CRYPTO_QUANT_CONFIG", "nope.toml")
    absent = run("config", "show")
    assert (bad.exit_code, absent.exit_code) == (3, 3)
    for heading, result in (("A .env file that cannot be read", bad), ("The file is missing", absent)):
        printed = as_in_a_guide(result.output, str(project))
        assert printed
        assert [line for line in printed if line not in headed(heading, guide).splitlines()] == []


def test_the_warning_about_the_live_account_goes_to_standard_error(project):
    (project / ".env").write_text("CRYPTO_QUANT_LIVE_ACCOUNT=x\n", encoding="utf-8")
    # A process of its own: pytest takes the log messages of this one.
    done = subprocess.run(
        [sys.executable, "-c", "from crypto_quant.cli import main; main()", "config", "diff"],
        capture_output=True,
        encoding="utf-8",
        check=True,
    )
    assert done.stdout == "no differences from the shipped profile\n"
    assert "CRYPTO_QUANT_LIVE_ACCOUNT" in done.stderr
    text = " ".join(headed("In a terminal and in a script", read(CLI)).split())
    assert "the warning about `CRYPTO_QUANT_LIVE_ACCOUNT` in `.env` go to standard error" in text


def test_the_exit_codes_of_the_command_line_guide():
    guide = works_today(read(CLI))
    table = set(map(int, re.findall(r"^\| (\d) \|", headed("Exit codes", guide), re.MULTILINE)))
    assert run("nothing").exit_code == 2
    assert table == {2} | {example.code for example in EXAMPLES}
    for path in command_paths(app):
        # The line "**Exit codes:** 0 ...; 3 ..." of the command, or "**Exit code:** 0."
        line = re.search(r"\*\*Exit codes?:\*\*(.*?)(?:\n\n|\Z)", headed(path, guide), re.DOTALL)
        assert line, path
        listed = {int(part.split()[0].strip(".,")) for part in line[1].split(";")}
        returned = {one.code for one in EXAMPLES if f"{one.command} ".startswith(f"{path} ")}
        assert returned <= listed <= table, path


def test_each_command_has_the_options_that_its_section_lists():
    guide = works_today(read(CLI))
    wrong = []
    for path in command_paths(app):
        command = typer.main.get_command(app)
        for word in path.split():
            command = getattr(command, "commands", {})[word]
        named = [parameter for parameter in command.params if parameter.param_type_name == "option"]
        options = {option for parameter in named for option in parameter.opts} | {"--help"}
        same = re.search(r"same options as `([^`]+)`", text := headed(path, guide))
        text = headed(same[1], guide) if same else text
        listed = set(re.findall(r"^\| `(--[\w-]+)", text, re.MULTILINE)) | set(
            re.findall(r"only option is\n`([^`]+)`", text)
        )
        if options != listed:
            wrong.append((path, options, listed))
    assert wrong == []


def test_the_quickstart_shows_the_shipped_file():
    assert blocks("toml", read(START)) == [profile_text()]


def documented(guide: str) -> Iterator[tuple[Any, Any, str]]:
    """``(module, object, signature)`` of each heading ``**`name(...)`**`` and of each ``- `.method(...)`` below it."""
    for module in public_modules():
        owner = None
        for method, text in re.findall(
            r"^(?:\*\*|- (?=`\.))`(\.?)(\w+\(.*?)`", headed(module.__name__, guide), re.MULTILINE
        ):
            name = text.split("(", 1)[0]
            if not method:
                owner = getattr(module, name)
            yield module, getattr(owner, name) if method else owner, text


def parameters(module: Any, text: str) -> list[tuple[str, Any, Any]]:
    """``(name, kind, default)`` of each parameter in a signature as a guide writes it."""
    head = text if " -> " in text else f"{text} -> None"
    function = ast.parse(f"def {head}: ...").body[0]
    assert isinstance(function, ast.FunctionDef)
    found, kinds = function.args, inspect.Parameter
    positional = [(kinds.POSITIONAL_ONLY, argument) for argument in found.posonlyargs]
    positional += [(kinds.POSITIONAL_OR_KEYWORD, argument) for argument in found.args]
    empty: list[ast.expr | None] = [None] * (len(positional) - len(found.defaults))
    defaults = empty + found.defaults
    pairs = [(kind, argument, default) for (kind, argument), default in zip(positional, defaults, strict=True)]
    pairs += [(kinds.VAR_POSITIONAL, found.vararg, None)] if found.vararg else []
    pairs += [(kinds.KEYWORD_ONLY, *pair) for pair in zip(found.kwonlyargs, found.kw_defaults, strict=True)]
    pairs += [(kinds.VAR_KEYWORD, found.kwarg, None)] if found.kwarg else []
    return [(argument.arg, kind, _value(module, default)) for kind, argument, default in pairs]


def _value(module: Any, default: ast.expr | None) -> Any:
    if default is None:
        return inspect.Parameter.empty
    return getattr(module, default.id) if isinstance(default, ast.Name) else ast.literal_eval(default)


def test_the_signatures_of_the_sdk_guide_are_those_of_the_code():
    wrong, seen = [], 0
    for module, found, text in documented(works_today(read("docs/sdk.md"))):
        real = [p for p in inspect.signature(found).parameters.values() if p.name != "self"]
        if parameters(module, text) != [(p.name, p.kind, p.default) for p in real]:
            wrong.append((module.__name__, text, str(inspect.signature(found))))
        seen += 1
    assert wrong == []
    assert seen > 50
