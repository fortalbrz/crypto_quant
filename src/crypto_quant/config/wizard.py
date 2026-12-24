"""What ``crypto-quant init`` writes, from the answers to its questions.

Pure: it asks nothing, prints nothing and writes nothing. Every default is a value of the shipped profile, and an
answer is judged by the schema, on the file that it would give.
"""

from __future__ import annotations

import tomllib
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, Literal

import tomlkit

from crypto_quant.config._machine import _USUAL_NAME, _named_variables
from crypto_quant.config.loader import profile_text
from crypto_quant.config.schema import SCHEMA, _has_control_character, validate

__all__ = [
    "Answers",
    "build_config",
    "default_answers",
    "env_template",
    "extras_for",
    "problem_with",
    "unusable_names",
]


@dataclass(frozen=True)
class Answers:
    """What the user chose. ``study`` and ``paper`` give the same file in this version."""

    goal: Literal["study", "paper"]
    store: str
    device: Literal["cpu", "cuda"]
    n_jobs: int


def default_answers() -> Answers:
    """Return the values of the shipped profile.

    Returns:
        The answers that an empty line gives.
    """
    data = tomllib.loads(profile_text())
    compute = data["compute"]
    return Answers(data["mode"], data["paths"]["store"], compute["device"], compute["n_jobs"])


def build_config(answers: Answers) -> str:
    """Write the shipped profile with the answers in it; its comments and order stay.

    Args:
        answers: The choices. ``mode`` stays as the profile has it, for both goals.

    Returns:
        The text of the file.
    """
    document: Any = tomlkit.parse(profile_text())
    document["paths"]["store"] = answers.store
    document["compute"]["device"] = answers.device
    document["compute"]["n_jobs"] = answers.n_jobs
    return tomlkit.dumps(document)


def problem_with(answers: Answers, path: str) -> str | None:
    """Judge one answer by the check of the file that it gives.

    Args:
        answers: The choices, with the answer to judge among them.
        path: The key of that answer, such as ``paths.store``.

    Returns:
        One line that says what is wrong, without the answer; None when the key is fine.
    """
    # The message of the check is for a file: its advice on TOML quoting is wrong for a typed answer.
    if _has_control_character(getattr(answers, path.rpartition(".")[2])):
        return f"{path} holds a control character, such as a tab. Type or paste the answer without it."
    try:
        text = build_config(answers)
        text.encode("utf-8")  # a byte that was not text reaches here as half a character
        data = tomllib.loads(text)
    except ValueError:
        return f"{path} holds a character that a file cannot hold."
    return next((issue.message for issue in validate(data, text, SCHEMA) if issue.path == path), None)


def env_template(text: str) -> str:
    """Write a ``.env`` file with the names that a configuration uses and no values.

    Args:
        text: A valid configuration file.

    Returns:
        A comment with the keys and an empty ``NAME=`` line for each variable; empty when the file names none.
        A table that is switched off names none, and a value that cannot be a name is left out.
    """
    names: dict[str, list[str]] = {}
    for path, name in _variables(text):
        if _USUAL_NAME.fullmatch(name):
            names.setdefault(name, []).append(path)
    return "".join(f"# {', '.join(paths)}\n{name}=\n" for name, paths in names.items())


def unusable_names(text: str) -> tuple[str, ...]:
    """Find the keys whose value cannot be the name of a variable, such as a key pasted in place of a name.

    Args:
        text: A valid configuration file.

    Returns:
        The paths of the keys, never their values.
    """
    return tuple(path for path, name in _variables(text) if not _USUAL_NAME.fullmatch(name))


def extras_for(answers: Answers) -> tuple[str, ...]:
    """Name the extras of the package that the choices need.

    Args:
        answers: The choices.

    Returns:
        Such as ``("PyCryptoQuant[gpu]",)``; empty when the base package is enough.
    """
    return ("PyCryptoQuant[gpu]",) if answers.device == "cuda" else ()


def _variables(text: str) -> tuple[tuple[str, str], ...]:
    data: Mapping[str, Any] = tomllib.loads(text)
    return tuple(_named_variables(data, ()))
