"""The documents say what the code does: public names, commands, keys, marks and links.

The documents are read inside the tests, never at import. Where there is no ``docs/`` folder (the server of
``tools/gpu_remote.py``, an unpacked sdist), each test that needs a document is skipped; beside ``docs/``, a missing
document is a failure.
"""

from __future__ import annotations

import importlib
import pkgutil
import re
import shlex
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path
from types import ModuleType

import pytest
import typer.main

import crypto_quant
from crypto_quant.cli._app import app
from crypto_quant.config.schema import SCHEMA, Schema

ROOT = Path(__file__).resolve().parents[1]
REEXPORTING = ("crypto_quant", "crypto_quant.testing")  # packages whose names are defined in their modules
VARIABLES = ("CRYPTO_QUANT_CONFIG", "CRYPTO_QUANT_LIVE_ACCOUNT")
NAUTECH = "It is not affiliated with, endorsed by or supported by Nautech Systems Pty Ltd"
GUIDES = ("docs/quickstart.md", "docs/sdk.md", "docs/cli.md")
# The first line of what cannot be run yet: of a "python" block, and of a "text" block with commands.
MILESTONES = "M0b|M0c|M1|M2|M3a|M4|M3b|M5a|M5b"
PLANNED_PYTHON = re.compile(rf"# planned: (?:{MILESTONES}) - does not run yet")
PLANNED_TEXT = re.compile(rf"planned: (?:{MILESTONES}|milestone not set) - not available yet")
# The languages of the blocks of a guide; "" is output, and every "text" block is planned.
FENCES = {"", "bash", "powershell", "text", "python", "json", "toml"}
# Ends the program at the first use of the network; one line, so that the lines of a guide keep their numbers.
NO_NETWORK = 'import sys; sys.addaudithook(lambda e, _: e in {"socket.connect", "socket.getaddrinfo"} and sys.exit(e))'
# Where the documents of the repository are, besides the Markdown files and llms*.txt of its root.
DOCUMENT_FOLDERS = ("docs", ".claude/skills", "src", "tests", "tools")
# A name with "(" that starts a line, indented or not, or follows three or more blanks: a signature of <python_api>.
SIGNATURE = re.compile(r"(?:^[ \t]*|(?<=   ))([A-Za-z_]\w*(?:\.\w+)*)\(", re.MULTILINE)
BLOCK_HEADER = re.compile(r"^# --- [^\n]*? --- \[((?:implemented|planned)[^\]]*)\]", re.MULTILINE)


def read(name: str) -> str:
    if not (ROOT / "docs").is_dir():
        pytest.skip("no docs/ folder beside the tests: these are not the files of a checkout")
    return (ROOT / name).read_text(encoding="utf-8")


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


def implemented_blocks(full: str) -> list[tuple[list[str], str]]:
    """``(modules, block)`` for each implemented block; the modules are the files that its title names."""
    found = []
    for mark, block in marked_blocks(full):
        if mark == "implemented":
            title = block.split(" --- [", 1)[0]
            paths = re.findall(r"([\w/]+)\.py", title)
            found.append(([f"crypto_quant.{path.replace('/', '.')}" for path in paths], block))
    return found


def names_missing_from_their_block(full: str) -> list[str]:
    """Public names that no implemented block of their own module holds; some packages only re-export."""
    missing = []
    for module in public_modules():
        if module.__name__ not in REEXPORTING:
            held = "\n".join(block for names, block in implemented_blocks(full) if module.__name__ in names)
            missing += [f"{module.__name__}.{n}" for n in getattr(module, "__all__", ()) if not has_word(n, held)]
    return missing


def signatures_of_nothing(full: str) -> list[str]:
    """Signatures of implemented blocks that no module of the block exports; "A.b(" is an attribute of A."""
    modules = {module.__name__: module for module in public_modules()}
    wrong = []
    for names, block in implemented_blocks(full):
        exported = {n: getattr(modules[m], n) for m in names for n in modules[m].__all__}
        for signature in SIGNATURE.findall(block):
            first, *attributes = signature.split(".")
            found = exported.get(first)
            for attribute in attributes:
                found = getattr(found, attribute, None)
            if found is None:
                wrong.append(f"{', '.join(names)}: {signature}")
    return wrong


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


def schema_keys(schema: Schema) -> dict[str, set[str]]:
    """The keys of each table of the schema; the key "*" of a named group is written "<name>"."""
    tables = {"(root)": set(schema.root)} | {f"[{table}]": set(keys) for table, keys in schema.tables.items()}
    for group, named in schema.named.items():
        for name, keys in named.items():
            tables[f"[{group}.{'<name>' if name == '*' else name}]"] = set(keys or {})
    return tables


def implemented_keys(full: str) -> dict[str, set[str]]:
    """The lines "table  key key ..." below "Keys of this release [implemented]:" in <config>."""
    listed = re.search(
        r"^Keys of this release \[implemented\]:\n((?:  .*\n)+)", section("config", full) + "\n", re.MULTILINE
    )
    assert listed, "<config> has no list of the implemented keys"
    lines = re.findall(r"^  (\(root\)|\[[^\]]+\]) +(.+)$", listed[1], re.MULTILINE)
    assert len(lines) == len(listed[1].splitlines()), "a line of the list is not a table and its keys"
    return {table: set(keys.split()) for table, keys in lines}


def list_lines(index: str) -> list[str]:
    """The lines below the first H2 that are neither empty nor a heading."""
    below = index[index.index("\n## ") :]
    return [line for line in below.splitlines() if line and not line.startswith("## ")]


def fences(text: str) -> list[tuple[str, str]]:
    """``(language, content)`` of each fenced block, in order."""
    return re.findall(r"^```(.*)\n((?:(?!```).*\n)*?)```$", text, re.MULTILINE)


def blocks(language: str, text: str) -> list[str]:
    return [content for found, content in fences(text) if found == language]


def readme_commands(readme: str) -> list[list[str]]:
    """The words after each ``crypto-quant`` of the shell blocks, up to a comment, a pipe or another sign of the shell."""
    code = "\n".join(blocks("bash", readme) + blocks("powershell", readme)).replace("\\\n", " ")
    return [shlex.split(words) for words in re.findall(r"(?<![\w./-])crypto-quant(?![\w./-])([^\n#|&;<>)]*)", code)]


def command_problem(words: list[str]) -> str | None:
    """What the app would refuse in these words."""
    command = typer.main.get_command(app)
    rest = iter(words)
    for word in rest:
        if word.startswith("-"):
            if word == "--help":
                continue
            option = next((p for p in command.params if word.split("=")[0] in {*p.opts, *p.secondary_opts}), None)
            if option is None:
                return f"unknown option {word}"
            if "=" not in word and not getattr(option, "is_flag", False):
                next(rest, None)
        elif word in (children := getattr(command, "commands", {})):
            command = children[word]
        elif children or not any(p.param_type_name == "argument" for p in command.params):
            return f"unknown command {word}"
    if getattr(command, "commands", None) and not any(word.startswith("-") for word in words):
        return "a group of commands, not a command"
    return None


def planned_commands(guide: str) -> list[list[str]]:
    """The words after ``crypto-quant`` of each line of a planned ``text`` block that starts with it."""
    lines = [line for block in blocks("text", guide) for line in block.splitlines()]
    return [line.split()[1:] for line in lines if line.startswith("crypto-quant ")]


def planned_in_full(full: str) -> set[str]:
    """The commands that <cli> gives a milestone; "providers list | test" stands for two of them."""
    lines = section("cli", full).split("\ndata ", 1)[1].splitlines()
    text = " ".join(re.sub(r"^\w* {3,}(?=\[)", "", line).strip() for line in lines if not line.lstrip().startswith("`"))
    found = set()
    for group in re.split(r"\[(?:M\d[a-c]?|milestone not set[^\]]*)\]", text)[1:]:
        usages = re.sub(r"\[[^\]]*\]|\([^)]*\)", "", re.split(r"(?<=\S) {3,}", group)[0])
        for usage in usages.split(","):
            names = [re.split(r"[^a-z ]", part.strip())[0].split() for part in usage.split("|")]
            found |= {" ".join(name if name is names[0] else [*names[0][:-1], *name]) for name in names if name}
    return found


def commands_in_output(guide: str) -> list[list[str]]:
    """The words of each line of a block without a language that is a command, not output."""
    lines = re.findall(r"^[$> ]*(?:uv run )?crypto-quant ([a-z].*)$", "\n".join(blocks("", guide)), re.MULTILINE)
    return [shlex.split(line) for line in lines]


def exists(words: list[str]) -> bool:
    """Whether the app has the command that starts these words, with each option that they name."""
    options = [word.split("=")[0] + "=x" for word in words if word.startswith("-")]
    paths = [path.split() for path in command_paths(app)]
    return any(words[: len(path)] == path and command_problem(path + options) is None for path in paths)


def works_today(guide: str) -> str:
    return guide.split("\n## Works today\n", 1)[1].split("\n## Planned\n", 1)[0]


def headed(title: str, text: str) -> str:
    """What stands under a heading, up to the next one that is not below it; empty without the heading."""
    found = re.search(rf"^(###+) {re.escape(title)}\n", text, re.MULTILINE)
    return re.split(rf"^##{{1,{len(found[1]) - 1}}} ", text[found.end() :], flags=re.MULTILINE)[0] if found else ""


def program_of(guide: str) -> str:
    """The Python blocks that run today, each line at its number in the guide; all other lines are empty."""
    lines, kept = guide.splitlines(), [NO_NETWORK]
    inside = False
    for number, line in enumerate(lines[1:], start=1):
        if line == "```python":
            inside = not lines[number + 1].startswith("# planned")
            kept.append("")
        else:
            inside = inside and line != "```"
            kept.append(line if inside else "")
    return "\n".join(kept) + "\n"


def documents(root: Path) -> Iterator[Path]:
    """The places that are read; nothing else, so no virtual environment, build output or untracked folder."""
    yield from root.glob("*.md")
    yield from root.glob("llms*.txt")
    for folder in DOCUMENT_FOLDERS:
        for path in (root / folder).rglob("*.md"):
            if not path.is_relative_to(root / "docs" / "research"):
                yield path


def text_of(document: Path) -> str:
    """The text of a document; a byte that is not UTF-8 is replaced, so that a stray file cannot end the test."""
    return document.read_text(encoding="utf-8", errors="replace")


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
    for document in documents(root):
        text = without_code(text_of(document))
        for link in re.findall(r"\]\(\s*<?([^)\s>]+)", text):
            if re.match(r"[a-z][a-z0-9+.-]*:|//", link):  # another site, or a mail address
                continue
            path, _, anchor = link.partition("#")
            target = (document.parent / path).resolve() if path else document
            found = target.is_relative_to(root) and target.exists()
            if found and anchor and target.suffix in {".md", ".txt"}:
                found = anchor in anchors(text_of(target))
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
    assert implemented_keys(full) == schema_keys(SCHEMA)
    assert [v for v in VARIABLES if not has_word(v, full)] == []


def test_marks_tell_the_truth(full):
    assert names_missing_from_their_block(full) == []  # nothing that exists is still called planned
    assert signatures_of_nothing(full) == []  # and nothing is called implemented that is not there
    own = {n for m in public_modules() if m.__name__ not in REEXPORTING for n in getattr(m, "__all__", ())}
    reexported = {n for m in public_modules() if m.__name__ in REEXPORTING for n in m.__all__}
    assert sorted(reexported - own) == []  # so the names of these packages are checked above
    assert sorted(set(commands_in_full(full)) - set(command_paths(app))) == []


def test_llms_txt_follows_the_format(index):
    assert re.match(r"# crypto-quant\n\n> ", index)
    assert len(re.findall(r"^# ", index, re.MULTILINE)) == 1
    assert list_lines(index)
    assert [line for line in list_lines(index) if not re.match(r"- \[[^\]]+\]\([^)\s]+\)", line)] == []


@pytest.mark.parametrize("name", ["README.md", *GUIDES])
def test_the_commands_of_the_bash_blocks_exist(name):
    commands = readme_commands(read(name))
    assert name == "docs/sdk.md" or {"init", "doctor"} <= {words[0] for words in commands if words}
    assert [(words, problem) for words in commands if (problem := command_problem(words))] == []


def test_the_guides_describe_every_command_and_every_public_name():
    commands, names = works_today(read("docs/cli.md")), works_today(read("docs/sdk.md"))
    assert [path for path in command_paths(app) if not headed(path, commands)] == []
    held = {module.__name__: headed(module.__name__, names) for module in public_modules()}
    assert [module for module, text in held.items() if not text] == []
    missing = [f"{m.__name__}.{n}" for m in public_modules() for n in m.__all__ if not has_word(n, held[m.__name__])]
    assert missing == []


@pytest.mark.parametrize("name", ["docs/quickstart.md", "docs/sdk.md"])
def test_the_python_blocks_of_the_guides_run(name, tmp_path):
    guide = read(name)
    program = program_of(guide)
    assert "import" in program.split("\n", 1)[1]
    done = subprocess.run(
        [sys.executable, "-X", "utf8", "-"],
        input=program,
        cwd=tmp_path,
        capture_output=True,
        encoding="utf-8",
        check=False,
    )
    assert done.returncode == 0, done.stderr
    printed = re.findall(r"^ *print\(.*\)  # (.+)$", program, re.MULTILINE)  # the SDK guide: a comment after each print
    assert done.stdout.splitlines() == printed or done.stdout in blocks("", guide)  # the quickstart: a block


@pytest.mark.parametrize("name", GUIDES)
def test_what_a_guide_calls_planned_is_marked_and_does_not_exist(name):
    guide = read(name)
    marks = [(PLANNED_TEXT, block) for block in blocks("text", guide)]
    marks += [(PLANNED_PYTHON, block) for block in blocks("python", guide) if block.startswith("# planned")]
    assert marks
    assert [first for mark, block in marks if not mark.fullmatch(first := block.split("\n", 1)[0])] == []
    assert planned_commands(guide)
    assert [words for words in planned_commands(guide) if exists(words)] == []
    planned = planned_in_full(read("llms-full.txt"))
    assert [words for words in planned_commands(guide) if not {words[0], " ".join(words[:2])} & planned] == []


def test_the_command_line_guide_shows_every_planned_command():
    shown = {" ".join(words[:n]) for words in planned_commands(read("docs/cli.md")) for n in (1, 2)}
    planned = planned_in_full(read("llms-full.txt"))
    assert {"test execution", "data gaps", "trade halt", "wallet revoke", "report"} <= planned
    assert sorted(planned - shown) == []


@pytest.mark.parametrize("name", GUIDES)
def test_no_block_hides_a_command_from_these_tests(name):
    guide = read(name)
    assert {language for language, _ in fences(guide)} <= FENCES
    assert [words for words in commands_in_output(guide) if command_problem(words)] == []


@pytest.mark.parametrize("name", ["README.md", *GUIDES])
def test_no_document_names_a_package_to_install(name):
    assert "pip install" not in " ".join(read(name).split())


def test_the_readme_disclaims(readme):
    text = " ".join(readme.split())
    assert NAUTECH in text
    assert "no relation to the company CryptoQuant" in text
    assert "financial or legal advice" in text


def test_relative_links_point_to_something():
    read("README.md")  # skipped without the documents
    assert dead_links(ROOT) == []
