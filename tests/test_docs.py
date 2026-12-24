"""The documents say what the code does: public names, commands, keys, marks and links.

The documents are read inside the tests, never at import: ``tools/gpu_remote.py`` sends ``tests/`` to a server
without them, and there each test that needs one is skipped.
"""

from __future__ import annotations

import importlib
import os
import pkgutil
import re
import shlex
from collections.abc import Iterator
from pathlib import Path
from types import ModuleType

import pytest
import typer.main

import crypto_quant
from crypto_quant.cli._app import app
from crypto_quant.config.schema import SCHEMA, Schema, join_path

ROOT = Path(__file__).resolve().parents[1]
VARIABLES = ("CRYPTO_QUANT_CONFIG", "CRYPTO_QUANT_LIVE_ACCOUNT")
NAUTECH = "It is not affiliated with, endorsed by or supported by Nautech Systems Pty Ltd"
# Folders that hold no document of the repository (build output and what git ignores), and the research notes.
SKIPPED_NAMES = frozenset(
    {".git", ".venv", ".dist-check", ".superpowers", ".pytest_cache", ".ruff_cache", "__pycache__", "htmlcov"}
)
SKIPPED_PATHS = frozenset({"build", "dist", "docs/research", "data/cache", "data/vendor", "data/drop", "data/store"})
BLOCK_HEADER = re.compile(r"^# --- [^\n]*? --- \[((?:implemented|planned)[^\]]*)\]", re.MULTILINE)


def read(name: str) -> str:
    path = ROOT / name
    if not path.is_file():
        pytest.skip(f"{name} is not beside the tests: tools/gpu_remote.py does not send the documents")
    return path.read_text(encoding="utf-8")


@pytest.fixture
def full() -> str:
    return read("llms-full.txt")


@pytest.fixture
def index() -> str:
    return read("llms.txt")


@pytest.fixture
def readme() -> str:
    return read("README.md")


def public_modules() -> Iterator[ModuleType]:
    """The package and every module without a part that starts with "_"; the command line is private."""
    yield crypto_quant
    for found in pkgutil.walk_packages(crypto_quant.__path__, "crypto_quant."):
        parts = found.name.split(".")[1:]
        if parts[0] != "cli" and not any(part.startswith("_") for part in parts):
            yield importlib.import_module(found.name)


def public_names() -> list[str]:
    return sorted({name for module in public_modules() for name in getattr(module, "__all__", ())})


def has_word(word: str, text: str) -> bool:
    return re.search(rf"(?<!\w){re.escape(word)}(?!\w)", text) is not None


def section(tag: str, text: str) -> str:
    return text.split(f"\n<{tag}>\n", 1)[1].split(f"\n</{tag}>\n", 1)[0]


def marked_blocks(full: str) -> list[tuple[str, str]]:
    """``(mark, block)`` for each ``# --- ... --- [mark]`` of <python_api>; a block reaches to the next one."""
    api = section("python_api", full)
    headers = list(BLOCK_HEADER.finditer(api))
    assert len(headers) == len(re.findall(r"^# --- ", api, re.MULTILINE)), "a block of <python_api> has no mark"
    ends = [header.start() for header in headers[1:]] + [len(api)]
    return [
        (header[1].split()[0].rstrip(":;"), api[header.start() : end])
        for header, end in zip(headers, ends, strict=True)
    ]


def mark_of(name: str, full: str) -> str | None:
    """The mark of the first block that holds the name; None when no block does."""
    return next((mark for mark, block in marked_blocks(full) if has_word(name, block)), None)


def implemented_blocks(full: str) -> str:
    return "\n".join(block for mark, block in marked_blocks(full) if mark == "implemented")


def command_paths(typer_app: typer.Typer) -> list[str]:
    """Every command that can be run, such as "init" and "config show"."""

    def walk(command: object, path: tuple[str, ...]) -> Iterator[str]:
        children = getattr(command, "commands", None)
        if children is None:
            yield " ".join(path)
            return
        for name, child in children.items():
            yield from walk(child, (*path, name))

    return list(walk(typer.main.get_command(typer_app), ()))


def commands_in_full(full: str) -> list[str]:
    """The commands that <cli> marks as implemented: the usages after the mark, separated by "|"."""
    found = []
    for usages in re.findall(r"\[implemented\] (.+)$", section("cli", full), re.MULTILINE):
        usage = re.sub(r"\[[^\]]*\]", " ", usages)  # options; their "|" does not separate usages
        for part in usage.split("|"):
            words = re.match(r"\s*([a-z]+(?: [a-z]+)*)", part)
            if words:
                found.append(words[1])
    return found


def schema_paths(schema: Schema) -> list[str]:
    """Every key of the schema as "table.key"; a key of a named table has the group and the name or "*"."""
    paths = [join_path((name,)) for name in schema.root]
    paths += [join_path((table, key)) for table, keys in schema.tables.items() for key in keys]
    paths += [
        join_path((group, name, key))
        for group, named in schema.named.items()
        for name, keys in named.items()
        for key in keys
    ]
    return paths


def list_lines(index: str) -> list[str]:
    """The lines below the first H2 that are neither empty nor a heading."""
    below = index[index.index("\n## ") :]
    return [line for line in below.splitlines() if line and not line.startswith("## ")]


def readme_commands(readme: str) -> list[list[str]]:
    """The words after ``crypto-quant`` of each line of a ``bash`` block that runs it."""
    commands = []
    for block in re.findall(r"^```bash\n(.*?)^```", readme, re.MULTILINE | re.DOTALL):
        for line in block.splitlines():
            words = shlex.split(line, comments=True)
            if "crypto-quant" in words:
                commands.append(words[words.index("crypto-quant") + 1 :])
    return commands


def command_problem(words: list[str]) -> str | None:
    """What the app would refuse in these words; the commands take no positional argument."""
    command = typer.main.get_command(app)
    rest = iter(words)
    for word in rest:
        if word.startswith("-"):
            option = next((p for p in command.params if word.split("=")[0] in {*p.opts, *p.secondary_opts}), None)
            if option is None:
                return f"unknown option {word}"
            if "=" not in word and not getattr(option, "is_flag", False):
                next(rest, None)
        elif word in (children := getattr(command, "commands", {})):
            command = children[word]
        else:
            return f"unknown command {word}"
    if getattr(command, "commands", None) and not any(word.startswith("-") for word in words):
        return "a group of commands, not a command"
    return None


def markdown_files(root: Path) -> Iterator[Path]:
    for folder, names, files in os.walk(root):
        inside = Path(folder).relative_to(root)
        names[:] = [n for n in names if n not in SKIPPED_NAMES and (inside / n).as_posix() not in SKIPPED_PATHS]
        yield from (Path(folder) / f for f in files if f.endswith(".md") or re.fullmatch(r"llms.*\.txt", f))


def without_code(text: str) -> str:
    text = re.sub(r"^ *(```+|~~~+).*?^ *\1 *$", "", text, flags=re.MULTILINE | re.DOTALL)
    return re.sub(r"(`+)(?!`).+?(?<!`)\1(?!`)", "", text, flags=re.DOTALL)


def anchors(text: str) -> set[str]:
    """The anchors that GitHub gives to the headings."""
    prose = re.sub(r"^ *(```+|~~~+).*?^ *\1 *$", "", text, flags=re.MULTILINE | re.DOTALL)
    found: set[str] = set()
    for title in re.findall(r"^#{1,6} +(.+?)[ #]*$", prose, re.MULTILINE):
        plain = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", title)
        slug = re.sub(r"[^\w\- ]", "", plain.lower()).replace(" ", "-")
        number = 0
        unique = slug
        while unique in found:
            number += 1
            unique = f"{slug}-{number}"
        found.add(unique)
    return found


def dead_links(root: Path) -> list[str]:
    """The relative links of the documents under ``root`` that point to no file or heading of the repository."""
    dead = []
    for document in markdown_files(root):
        text = without_code(document.read_text(encoding="utf-8"))
        for link in re.findall(r"\]\(\s*<?([^)\s>]+)", text):
            if re.match(r"[a-z][a-z0-9+.-]*:|//", link):  # another site, or a mail address
                continue
            path, _, anchor = link.partition("#")
            target = (document.parent / path).resolve() if path else document
            found = target.is_relative_to(root) and target.exists()
            if found and anchor and target.suffix in {".md", ".txt"}:
                found = anchor in anchors(target.read_text(encoding="utf-8"))
            if not found:
                dead.append(f"{document.relative_to(root).as_posix()}: {link}")
    return sorted(dead)


def test_each_public_module_says_what_is_public():
    missing = [module.__name__ for module in public_modules() if not hasattr(module, "__all__")]
    assert missing == []
    broken = [f"{m.__name__}.{n}" for m in public_modules() for n in getattr(m, "__all__", ()) if not hasattr(m, n)]
    assert broken == []


def test_public_names_are_in_the_reference(full):
    api = "\n".join(block for _, block in marked_blocks(full))
    assert [n for n in public_names() if not has_word(n, api)] == []


def test_commands_keys_and_variables_are_in_the_reference(full):
    assert sorted(set(command_paths(app)) - set(commands_in_full(full))) == []
    config = section("config", full)
    assert [k for k in schema_paths(SCHEMA) if not has_word(k.split(".")[-1], config)] == []
    assert [v for v in VARIABLES if not has_word(v, full)] == []


def test_marks_tell_the_truth(full):
    for name in public_names():
        assert mark_of(name, full) == "implemented", name  # nothing that exists is still called planned
    for name in re.findall(r"^([a-z_]+)\(", implemented_blocks(full), re.MULTILINE):
        assert name in public_names(), name  # and nothing is called implemented that is not there
    assert sorted(set(commands_in_full(full)) - set(command_paths(app))) == []


def test_llms_txt_follows_the_format(index):
    assert re.match(r"# crypto-quant\n\n> ", index)
    assert len(re.findall(r"^# ", index, re.MULTILINE)) == 1
    assert list_lines(index)
    assert [line for line in list_lines(index) if not re.match(r"- \[[^\]]+\]\([^)\s]+\)", line)] == []


def test_the_commands_of_the_readme_exist(readme):
    commands = readme_commands(readme)
    assert {"init", "doctor"} <= {words[0] for words in commands if words}
    assert [(words, problem) for words in commands if (problem := command_problem(words))] == []


def test_the_readme_disclaims_and_names_no_package_to_install(readme):
    text = " ".join(readme.split())
    assert NAUTECH in text
    assert "no relation to the company CryptoQuant" in text
    assert "financial or legal advice" in text
    assert "pip install" not in text


def test_relative_links_point_to_something():
    read("README.md")  # skipped without the documents
    assert dead_links(ROOT) == []
