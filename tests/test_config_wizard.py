"""What ``init`` writes: the file from the answers, the ``.env`` names, the extras and the exclusive writer."""

from __future__ import annotations

import os
import tomllib
from dataclasses import replace
from pathlib import Path

import pytest

from crypto_quant.config import wizard
from crypto_quant.config.doctor import check_free, create_file
from crypto_quant.config.loader import profile_text
from crypto_quant.config.schema import validate
from crypto_quant.config.wizard import (
    Answers,
    build_config,
    default_answers,
    env_template,
    extras_for,
    problem_with,
    unusable_names,
)
from crypto_quant.errors import ConfigError, ConfigExistsError

ANSWERS = Answers("study", "D:\\data\\store", "cuda", 4)


def test_the_defaults_come_from_the_profile(monkeypatch):
    assert default_answers() == Answers("paper", "data/store", "cpu", 1)
    changed = profile_text().replace("n_jobs = 1", "n_jobs = 7").replace('"data/store"', '"other"')
    monkeypatch.setattr(wizard, "profile_text", lambda: changed)
    assert default_answers() == Answers("paper", "other", "cpu", 7)


def test_the_default_answers_give_the_profile_byte_for_byte():
    assert build_config(default_answers()) == profile_text()


def test_the_result_is_always_valid():
    text = build_config(ANSWERS)
    data = tomllib.loads(text)
    assert validate(data, text) == ()
    assert data["paths"]["store"] == "D:\\data\\store"
    assert (data["compute"]["device"], data["compute"]["n_jobs"], data["mode"]) == ("cuda", 4, "paper")


def test_only_three_values_change_and_comments_stay():
    old, new = profile_text().splitlines(), build_config(ANSWERS).splitlines()
    changed = [(a, b) for a, b in zip(old, new, strict=True) if a != b]
    assert [a.split()[0] for a, _ in changed] == ["store", "device", "n_jobs"]
    assert all(a.partition("#")[2] == b.partition("#")[2] for a, b in changed)


@pytest.mark.parametrize("store", ['say "hi"', "it's", "[red]x[/red]", "unset ", "a\\", "dados-ação-日本", '"""'])
def test_any_text_is_kept_as_typed(store):
    answers = replace(ANSWERS, store=store)
    assert problem_with(answers, "paths.store") is None
    assert tomllib.loads(build_config(answers))["paths"]["store"] == store


@pytest.mark.parametrize(
    ("changed", "path"),
    [
        ({"store": "unset"}, "paths.store"),
        ({"store": "a\x00b"}, "paths.store"),
        ({"store": "a\x7fb"}, "paths.store"),
        ({"store": "a\udc81b"}, "paths.store"),
        ({"device": "gpu"}, "compute.device"),
        ({"device": "unset"}, "compute.device"),
        ({"n_jobs": 0}, "compute.n_jobs"),
    ],
)
def test_a_wrong_answer_is_explained_in_one_line(changed, path):
    problem = problem_with(replace(default_answers(), **changed), path)
    assert problem
    assert path in problem
    assert "\n" not in problem


def test_env_template_holds_names_only():
    text = '[a]\napi_key_env = "K"\napi_secret_env = "S"\nother_env = ""\n[b]\nenabled = false\nkey_env = "OFF"\n'
    lines = env_template(text).splitlines()
    assert [line for line in lines if not line.startswith("#")] == ["K=", "S="]
    assert "# a.api_key_env" in lines
    assert unusable_names(text) == ()


def test_env_template_writes_a_name_once():
    lines = env_template('a_env = "K"\nb_env = "K"\n').splitlines()
    assert lines.count("K=") == 1
    assert "# a_env, b_env" in lines


@pytest.mark.parametrize("pasted", ["sk-AbC123secret", "AbC123secret==", "abc123secret"])
def test_env_template_leaves_out_what_cannot_be_a_name(pasted):
    text = f'[a]\napi_key_env = "{pasted}"\n'
    assert env_template(text) == ""
    assert unusable_names(text) == ("a.api_key_env",)


def test_the_shipped_profile_names_no_variable():
    assert env_template(profile_text()) == ""


def test_extras():
    assert extras_for(ANSWERS) == ("PyCryptoQuant[gpu]",)
    assert extras_for(default_answers()) == ()


def test_create_file_writes_the_exact_bytes(tmp_path):
    create_file(tmp_path / "f", b"a\nb\n")
    assert (tmp_path / "f").read_bytes() == b"a\nb\n"


@pytest.mark.skipif(os.name == "nt", reason="Windows has no rights of group and others")
def test_create_file_is_private_when_asked(tmp_path):
    create_file(tmp_path / ".env", b"K=\n", 0o600)
    assert (tmp_path / ".env").stat().st_mode & 0o777 == 0o600


def test_create_file_opens_with_the_mode_and_exclusively(tmp_path, monkeypatch):
    seen = []
    real = os.open

    def spy(path, flags, mode=0o777):
        seen.append((flags & os.O_EXCL, mode))
        return real(path, flags, mode)

    monkeypatch.setattr(os, "open", spy)
    create_file(tmp_path / ".env", b"K=\n", 0o600)
    assert seen == [(os.O_EXCL, 0o600)]


@pytest.mark.parametrize("kind", ["file", "folder", "broken link"])
def test_whatever_is_there_is_kept(tmp_path, kind):
    path = tmp_path / "f"
    if kind == "file":
        path.write_bytes(b"old")
    elif kind == "folder":
        path.mkdir()
    else:
        try:
            path.symlink_to(tmp_path / "nothing")
        except OSError:
            pytest.skip("this system does not let the user make links")
    for act in (lambda: check_free(path), lambda: create_file(path, b"new")):
        with pytest.raises(ConfigExistsError, match="doctor"):
            act()
    assert os.path.lexists(path)
    assert not (tmp_path / "nothing").exists()
    if kind == "file":
        assert path.read_bytes() == b"old"


def test_check_free_wants_the_folder(tmp_path):
    with pytest.raises(ConfigError, match="no folder") as error:
        check_free(tmp_path / "gone" / "config.toml")
    assert not isinstance(error.value, ConfigExistsError)
    assert not (tmp_path / "gone").exists()


@pytest.mark.parametrize("failure", [OSError(28, "No space left on device"), KeyboardInterrupt()])
def test_a_failed_write_leaves_nothing(tmp_path, monkeypatch, failure):
    def fail(handle):
        raise failure

    monkeypatch.setattr(os, "fsync", fail)
    with pytest.raises(ConfigError if isinstance(failure, OSError) else KeyboardInterrupt):
        create_file(tmp_path / "f", b"data")
    assert list(tmp_path.iterdir()) == []


def test_something_at_the_path_is_never_opened(tmp_path, monkeypatch):
    """On Windows O_EXCL goes through a broken link; this holds where no link can be made."""
    path = tmp_path / "f"
    real = os.path.lexists
    opened = []
    monkeypatch.setattr(os.path, "lexists", lambda other: other == path or real(other))
    monkeypatch.setattr(os, "open", lambda *args: opened.append(args))
    with pytest.raises(ConfigExistsError):
        create_file(path, b"new")
    assert opened == []


def test_a_file_that_comes_between_the_look_and_the_open_is_kept(tmp_path, monkeypatch):
    path = tmp_path / "f"
    path.write_bytes(b"old")
    real = os.path.lexists
    looks = []

    def blind_once(other):
        looks.append(other)
        return len(looks) > 1 and real(other)

    monkeypatch.setattr(os.path, "lexists", blind_once)
    with pytest.raises(ConfigExistsError):
        create_file(path, b"new")
    assert path.read_bytes() == b"old"


def test_a_part_of_a_file_that_cannot_be_removed_is_named(tmp_path, monkeypatch):
    def full(handle):
        raise OSError(28, "No space left on device")

    def refuse(path, **kwargs):
        raise PermissionError(13, "Access is denied")

    monkeypatch.setattr(os, "fsync", full)
    monkeypatch.setattr(Path, "unlink", refuse)
    with pytest.raises(ConfigError) as error:
        create_file(tmp_path / "f", b"data")
    assert str(tmp_path / "f") in str(error.value)
    assert "No space left on device" in str(error.value)
    assert "was left" in str(error.value)


@pytest.mark.parametrize(
    ("changed", "path"),
    [({"store": "a\tb"}, "paths.store"), ({"store": "a\x7fb"}, "paths.store"), ({"device": "c\tpu"}, "compute.device")],
)
def test_a_control_character_gets_no_advice_on_toml(changed, path):
    problem = problem_with(replace(default_answers(), **changed), path)
    assert problem == f"{path} holds a control character, such as a tab. Type or paste the answer without it."
