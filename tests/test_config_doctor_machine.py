"""The checks of the machine, and ``crypto-quant doctor`` with them."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
from typing import NamedTuple

import pytest

from crypto_quant.cli import config_cmds
from crypto_quant.config import _machine
from crypto_quant.config.doctor import CHECKS, Finding, check_machine
from crypto_quant.config.loader import load_settings, profile_text
from crypto_quant.errors import DependencyError
from tests.config_samples import SAMPLE, SAMPLE_TEXT
from tests.conftest import edit, run


class Usage(NamedTuple):
    total: int
    used: int
    free: int


GIT = shutil.which("git")
needs_git = pytest.mark.skipif(GIT is None, reason="git is not installed")
posix_only = pytest.mark.skipif(os.name == "nt", reason="Windows has no rights of group and others")


@pytest.fixture(autouse=True)
def _plain_git(tmp_path, monkeypatch):
    """Git sees only the temporary folder: no configuration of this machine, no repository above."""
    for name in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "K"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", os.devnull)
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path.parent))


@pytest.fixture
def settings(project):
    return load_settings()


@pytest.fixture
def settings_of(empty_folder):
    """Settings of the sample file, with the given values of ``providers.deribit``."""

    def make(enabled=True, api_key_env="K"):
        old = 'enabled = false\naccept_terms = ""\napi_key_env = ""\n'
        new = f'enabled = {str(enabled).lower()}\naccept_terms = ""\napi_key_env = {json.dumps(api_key_env)}\n'
        assert old in SAMPLE_TEXT
        (empty_folder / "config.toml").write_text(SAMPLE_TEXT.replace(old, new), encoding="utf-8")
        return load_settings(schema=SAMPLE)

    return make


@pytest.fixture
def settings_with_env(empty_folder, settings_of):
    (empty_folder / ".env").write_text("K=hunter2\n", encoding="utf-8")
    return settings_of()


def git(folder, *args):
    subprocess.run([GIT or "git", "-C", str(folder), *args], check=True, capture_output=True)  # ruff: ignore[subprocess-without-shell-equals-true]


@pytest.fixture
def repository(project):
    """The project as a git repository where ``.env`` is committed."""
    (project / ".env").write_text("K=hunter2\n", encoding="utf-8")
    git(project, "init", "-q")
    git(project, "add", "-f", ".env")
    git(project, "-c", "user.name=test", "-c", "user.email=test@localhost", "commit", "-qm", "test")
    return project


@pytest.fixture
def git_project(repository):
    return load_settings()


def found(settings, name):
    return [finding for finding in check_machine(settings) if finding.name == name]


def one(settings, name):
    (finding,) = found(settings, name)
    return finding


def problems(settings):
    return [finding.name for finding in check_machine(settings) if finding.status == "problem"]


def test_a_failing_check_does_not_stop_the_others(settings):
    def broken(_):
        raise OSError("secret detail")

    result = check_machine(settings, (broken, lambda s: [Finding("x", "ok", "")]))
    assert [(f.name, f.status) for f in result] == [("broken", "problem"), ("x", "ok")]
    assert "secret detail" not in result[0].detail
    assert "OSError" in result[0].detail


def test_a_check_that_fails_halfway_keeps_no_secret(settings):
    def half(_):
        yield Finding("first", "ok", "")
        raise ValueError("secret detail")

    result = check_machine(settings, (half,))
    assert [(f.name, f.status) for f in result] == [("half", "problem")]
    assert "secret detail" not in result[0].detail


def test_the_checks_of_this_milestone(settings):
    assert [check.__name__ for check in CHECKS] == ["variables", "compute", "store", "git", "env_rights"]
    assert not problems(settings)


@pytest.mark.parametrize("line", ["K=hunter2", "K==hunter2"])
def test_values_of_variables_never_appear(empty_folder, settings_of, line):
    (empty_folder / ".env").write_text(f"{line}\n", encoding="utf-8")
    assert all("hunter2" not in f.name + f.detail for f in check_machine(settings_of()))


def test_a_set_variable_names_its_origin(settings_with_env, settings_of, monkeypatch):
    finding = one(settings_with_env, "K")
    assert (finding.status, finding.detail) == ("ok", "providers.deribit.api_key_env: set in the .env file")
    monkeypatch.setenv("K", "other-value")
    finding = one(settings_of(), "K")
    assert (finding.status, finding.detail) == ("ok", "providers.deribit.api_key_env: set in the environment")


def test_unused_variables_are_not_a_problem(settings_of):
    assert not problems(settings_of(enabled=True, api_key_env=""))  # empty name: not used
    assert not problems(settings_of(enabled=False, api_key_env="K"))
    assert problems(settings_of(enabled=True, api_key_env="K")) == ["K"]
    assert not found(settings_of(enabled=False, api_key_env="K"), "K")


@pytest.mark.parametrize("pasted", ["sk-AbC123secret", "AbC123secret=="])
def test_a_key_pasted_in_place_of_a_name_is_not_shown(settings_of, pasted):
    result = check_machine(settings_of(api_key_env=pasted))
    assert all("AbC123" not in f.name + f.detail for f in result)
    assert [f.name for f in result if f.status == "problem"] == ["providers.deribit.api_key_env"]


def test_a_name_that_env_hides_is_not_shown(empty_folder, settings_of):
    (empty_folder / ".env").write_text("ABC123==\n", encoding="utf-8")  # a padded key, alone on its line
    result = check_machine(settings_of(api_key_env="ABC123"))
    assert all("ABC123" not in f.name + f.detail for f in result)


def test_a_device_that_works(settings):
    finding = one(settings, "compute")
    assert (finding.status, finding.detail) == ("ok", "device cpu works")


def test_a_device_that_does_not_work(settings, monkeypatch):
    def missing(device):
        raise DependencyError('install "PyCryptoQuant[gpu]"')

    monkeypatch.setattr(_machine, "array_module", missing)
    finding = one(settings, "compute")
    assert (finding.status, finding.detail) == ("problem", 'install "PyCryptoQuant[gpu]"')


@pytest.mark.parametrize(("free", "status"), [(5 * 10**9, "ok"), (5 * 10**9 - 1, "warn")])
def test_free_disk_space(settings, monkeypatch, free, status):
    monkeypatch.setattr(shutil, "disk_usage", lambda path: Usage(10**12, 0, free))
    assert one(settings, "disk").status == status


def test_the_store_is_tried_in_its_nearest_parent_and_nothing_is_created(project, monkeypatch):
    edit(project, 'store = "data/store"', 'store = "deep/er/store"')
    asked = []
    real = tempfile.TemporaryFile
    monkeypatch.setattr(tempfile, "TemporaryFile", lambda **kw: asked.append(kw["dir"]) or real(**kw))
    before = sorted(project.rglob("*"))
    assert one(load_settings(), "store").status == "ok"
    assert asked == [project]
    assert sorted(project.rglob("*")) == before


def test_a_file_in_the_way_of_the_store(project):
    (project / "data").write_text("", encoding="utf-8")
    assert one(load_settings(), "store").status == "problem"


def test_a_folder_that_cannot_be_written(settings, monkeypatch):
    def refuse(**kwargs):
        raise PermissionError(13, "secret detail")

    monkeypatch.setattr(tempfile, "TemporaryFile", refuse)
    finding = one(settings, "store")
    assert finding.status == "problem"
    assert "PermissionError" in finding.detail
    assert "secret detail" not in finding.detail


def test_the_test_file_is_removed_after_an_error(settings, project, monkeypatch):
    real = tempfile.TemporaryFile

    def full_disk(**kwargs):
        file = real(**kwargs)

        def fail(data):
            raise OSError(28, "No space left on device")

        file.write = fail
        return file

    monkeypatch.setattr(tempfile, "TemporaryFile", full_disk)
    before = sorted(project.rglob("*"))
    assert one(settings, "store").status == "problem"
    assert sorted(project.rglob("*")) == before


@needs_git
def test_tracked_secret_file_is_a_problem(git_project):
    assert ("git", "problem") in {(f.name, f.status) for f in check_machine(git_project)}
    detail = one(git_project, "git").detail
    assert ".env" in detail
    assert "config.toml" not in detail
    assert "hunter2" not in detail


@needs_git
def test_the_real_name_of_the_configuration_file_is_looked_up(repository):
    git(repository, "rm", "-q", "--cached", ".env")
    (repository / "my [own].toml").write_text(profile_text(), encoding="utf-8")
    git(repository, "add", "my [own].toml")
    finding = one(load_settings("my [own].toml"), "git")
    assert finding.status == "problem"
    assert "my [own].toml" in finding.detail
    assert one(load_settings(), "git").status == "ok"  # config.toml is not tracked


def test_no_repository(settings):
    finding = one(settings, "git")
    assert finding.status == "ok"
    assert "could not" not in finding.detail


def test_no_git(settings, monkeypatch):
    monkeypatch.setattr(shutil, "which", lambda name: None)
    finding = one(settings, "git")
    assert (finding.status, finding.detail) == ("ok", "git is not installed")


@pytest.mark.parametrize(
    "outcome",
    [
        subprocess.CompletedProcess([], 128, b"", b"fatal: detected dubious ownership in repository at 'secret'"),
        subprocess.TimeoutExpired("git", 10),
        PermissionError(13, "secret"),
    ],
    ids=["ownership", "time", "start"],
)
def test_git_that_fails_says_that_it_could_not_check(settings, monkeypatch, outcome):
    calls = []

    def fake(args, **kwargs):
        calls.append((args, kwargs))
        if isinstance(outcome, Exception):
            raise outcome
        return outcome

    monkeypatch.setattr(shutil, "which", lambda name: "git")
    monkeypatch.setattr(subprocess, "run", fake)
    monkeypatch.setenv("GIT_DIR", "elsewhere")
    finding = one(settings, "git")
    assert finding.status == "ok"
    assert "could not be checked" in finding.detail
    assert "secret" not in finding.detail
    ((args, kwargs),) = calls
    assert args[args.index("ls-files") :][:3] == ["ls-files", "-z", "--"]
    assert [name.rpartition(")")[2] for name in args[-2:]] == ["config.toml", ".env"]
    assert "config" not in args
    assert "shell" not in kwargs
    assert kwargs["timeout"]
    assert kwargs["cwd"] == settings.source.parent
    assert kwargs["env"]["GIT_OPTIONAL_LOCKS"] == "0"
    assert kwargs["env"]["GIT_TERMINAL_PROMPT"] == "0"
    assert "GIT_DIR" not in kwargs["env"]


@posix_only
@pytest.mark.parametrize(("mode", "statuses"), [(0o600, []), (0o640, ["warn"]), (0o604, ["warn"])])
def test_the_rights_of_the_env_file(project, mode, statuses):
    (project / ".env").write_text("K=x\n", encoding="utf-8")
    (project / ".env").chmod(mode)
    assert [f.status for f in found(load_settings(), ".env")] == statuses


@posix_only
def test_no_env_file_no_finding(settings):
    assert not found(settings, ".env")


@pytest.mark.skipif(os.name != "nt", reason="only on Windows")
def test_the_rights_are_not_checked_on_windows(project):
    (project / ".env").write_text("K=x\n", encoding="utf-8")
    assert not found(load_settings(), ".env")


# --- the command ---


@pytest.fixture
def enough_space(monkeypatch):
    monkeypatch.setattr(shutil, "disk_usage", lambda path: Usage(10**12, 0, 10**12))


def broken_file(project):
    edit(project, "seed =", "sede =")


@pytest.mark.parametrize("args", [("--check",), ()], ids=["check", "repair"])
def test_doctor_lists_the_checks_of_a_healthy_machine(project, enough_space, args):
    before = sorted(project.rglob("*"))
    result = run("doctor", *args)
    assert result.exit_code == 0, result.output
    assert "nothing to repair" in result.stdout
    assert "checks of the machine:" in result.stdout
    assert "ok       compute: device cpu works" in result.stdout
    assert sorted(project.rglob("*")) == before


@needs_git
@pytest.mark.parametrize("args", [("--check",), ()], ids=["check", "repair"])
def test_doctor_exits_1_for_a_problem_of_the_machine(repository, args):
    result = run("doctor", *args)
    assert result.exit_code == 1, result.output
    assert "problem  git:" in result.stdout
    assert "hunter2" not in result.output


@pytest.mark.parametrize("args", [("--check",), ()], ids=["check", "no terminal"])
def test_a_wrong_file_skips_the_checks_of_the_machine(project, args):
    broken_file(project)
    result = run("doctor", *args)
    assert result.exit_code == 3
    assert "checks of the machine are skipped" in result.stdout
    assert "compute:" not in result.stdout


def test_a_file_that_is_not_toml_skips_them_too(project):
    (project / "config.toml").write_text("mode = [\n", encoding="utf-8")
    result = run("doctor")
    assert result.exit_code == 3
    assert "checks of the machine are skipped" in result.stdout


@pytest.mark.parametrize(("answer", "code"), [("y\n", 0), ("n\n", 3)])
def test_after_a_repair_the_new_file_is_checked(project, enough_space, monkeypatch, answer, code):
    monkeypatch.setattr(config_cmds, "interactive", lambda: True)
    broken_file(project)
    result = run("doctor", input=answer)
    assert result.exit_code == code, result.output
    assert ("compute: device cpu works" in result.stdout) is (code == 0)
    assert ("checks of the machine are skipped" in result.stdout) is (code == 3)


def test_json_of_a_good_file(project, enough_space):
    result = run("doctor", "--json")
    assert result.exit_code == 0, result.output
    document = json.loads(result.stdout)
    assert document["issues"] == []
    assert {"name": "compute", "status": "ok", "detail": "device cpu works"} in document["findings"]


def test_json_of_a_wrong_file_changes_and_asks_nothing(project, monkeypatch):
    monkeypatch.setattr(config_cmds, "interactive", lambda: True)
    broken_file(project)
    before = (project / "config.toml").read_bytes()
    result = run("doctor", "--json", input="y\n")
    assert result.exit_code == 3
    document = json.loads(result.stdout)
    assert document["findings"] == []
    assert sorted(issue["code"] for issue in document["issues"]) == ["missing_key", "unknown_key"]
    assert set(document["issues"][0]) == {"code", "path", "line", "message", "suggestion"}
    assert (project / "config.toml").read_bytes() == before
    assert sorted(path.name for path in project.iterdir()) == ["config.toml"]


def test_json_of_a_file_that_is_not_toml(project):
    (project / "config.toml").write_text("mode = [\n", encoding="utf-8")
    result = run("doctor", "--json")
    assert result.exit_code == 3
    assert [issue["code"] for issue in json.loads(result.stdout)["issues"]] == ["syntax"]


@pytest.mark.parametrize("name", ["config.toml", ".env"])
def test_json_of_a_file_that_cannot_be_read(project, name):
    path = project / name
    if name == "config.toml":
        path.unlink()
    else:
        path.write_bytes(b"\xff\xfe")
    result = run("doctor", "--json")
    assert result.exit_code == 3
    assert result.stdout == ""
    assert "error:" in result.stderr


@needs_git
def test_json_with_a_problem_of_the_machine(repository):
    result = run("doctor", "--json")
    assert result.exit_code == 1
    assert [f["status"] for f in json.loads(result.stdout)["findings"] if f["name"] == "git"] == ["problem"]
    assert "hunter2" not in result.output
