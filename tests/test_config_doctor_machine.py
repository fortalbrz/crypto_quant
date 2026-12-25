"""The checks of the machine, and ``crypto-quant doctor`` with them."""

from __future__ import annotations

import importlib
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import NamedTuple

import pytest

from crypto_quant.cli import config_cmds
from crypto_quant.config import _machine
from crypto_quant.config._machine import check_git, check_store
from crypto_quant.config.doctor import CHECKS, Finding, check_compute, check_machine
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
    assert [check.__name__ for check in CHECKS] == [
        "check_plugins",
        "check_variables",
        "check_compute",
        "check_store",
        "check_git",
        "check_env_rights",
    ]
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


def test_a_check_that_fails_is_named_like_its_findings(settings, monkeypatch):
    def fail(device):
        raise RuntimeError("secret detail")

    monkeypatch.setattr(_machine, "array_module", fail)
    (finding,) = check_machine(settings, (check_compute,))
    assert (finding.name, finding.status) == ("compute", "problem")


def test_a_device_that_does_not_work(settings, monkeypatch):
    def missing(device):
        raise DependencyError("run `uv sync --inexact --extra gpu`")

    monkeypatch.setattr(_machine, "array_module", missing)
    finding = one(settings, "compute")
    assert (finding.status, finding.detail) == ("problem", "run `uv sync --inexact --extra gpu`")


@pytest.mark.parametrize(
    ("least", "free", "status"),
    [("5", 5 * 10**9, "ok"), ("5", 5 * 10**9 - 1, "warn"), ("0.5", 5 * 10**8, "ok"), ("0.5", 5 * 10**8 - 1, "warn")],
)
def test_free_disk_space_is_compared_with_the_file(project, monkeypatch, least, free, status):
    edit(project, "min_free_gb = 5 ", f"min_free_gb = {least} ")
    monkeypatch.setattr(shutil, "disk_usage", lambda path: Usage(10**12, 0, free))
    finding = one(load_settings(), "disk")
    assert finding.status == status
    assert (f"less than recorder.min_free_gb = {least}" in finding.detail) == (status == "warn")


PROBE = ".crypto-quant-doctor-"


@pytest.fixture
def probes(monkeypatch):
    """Every file that the check of the store opens."""
    opened = []
    real = os.open

    def spy(path, *args, **kwargs):
        if Path(path).name.startswith(PROBE):
            opened.append(Path(path))
        return real(path, *args, **kwargs)

    monkeypatch.setattr(os, "open", spy)
    return opened


def test_the_store_is_tried_in_its_nearest_parent_and_nothing_is_created(project, probes):
    edit(project, 'store = "data/store"', 'store = "deep/er/store"')
    before = sorted(project.rglob("*"))
    assert one(load_settings(), "store").status == "ok"
    assert [path.parent for path in probes] == [project]
    assert sorted(project.rglob("*")) == before


def test_a_file_in_the_way_of_the_store(project):
    (project / "data").write_text("", encoding="utf-8")
    assert one(load_settings(), "store").status == "problem"


def test_a_folder_that_cannot_be_written_is_tried_once(settings, monkeypatch):
    real = os.open
    tries = []

    def refuse(path, *args, **kwargs):
        if not Path(path).name.startswith(PROBE):
            return real(path, *args, **kwargs)
        tries.append(path)
        raise PermissionError(13, "secret detail")

    monkeypatch.setattr(os, "open", refuse)
    finding = one(settings, "store")
    assert len(tries) == 1
    assert finding.status == "problem"
    assert "PermissionError" in finding.detail
    assert "secret detail" not in finding.detail


def test_the_test_file_is_removed_after_an_error(settings, project, probes, monkeypatch):
    real = os.write
    seen = []

    def full_disk(handle, data):
        if data != b"x":
            return real(handle, data)
        seen.extend(path.name for path in project.iterdir() if path.name.startswith(PROBE))
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(os, "write", full_disk)
    before = sorted(project.rglob("*"))
    assert one(settings, "store").status == "problem"
    assert len(probes) == 1
    assert sorted(project.rglob("*")) == before
    if os.name != "nt":  # the name is gone before anything is written: a process that is killed leaves nothing
        assert not seen


def test_free_space_that_cannot_be_asked_keeps_the_store_finding(settings, monkeypatch):
    def fail(path):
        raise FileNotFoundError(2, "secret detail")

    monkeypatch.setattr(shutil, "disk_usage", fail)
    result = {f.name: f for f in check_machine(settings)}
    assert result["store"].status == "ok"
    assert result["disk"].status == "warn"
    assert "not known" in result["disk"].detail
    assert "secret" not in result["disk"].detail


def test_a_store_of_which_no_part_exists(settings, monkeypatch):
    monkeypatch.setattr(Path, "exists", lambda self, **kwargs: False)  # such as a drive that is not there
    (finding,) = check_machine(settings, (check_store,))
    assert (finding.name, finding.status) == ("store", "problem")
    assert "no part of the path of paths.store exists" in finding.detail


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


def test_no_git(settings, project, monkeypatch):
    monkeypatch.setenv("PATH", str(project / "nothing"))
    finding = one(settings, "git")
    assert (finding.status, finding.detail) == ("ok", "git is not installed")


@pytest.mark.parametrize(
    "outcome",
    [
        subprocess.CompletedProcess([], 128, b"", b"fatal: detected dubious ownership in repository at 'secret'"),
        subprocess.CompletedProcess(
            [], 128, b"", b"fatal: not a git repository: 'secret'"
        ),  # a .git file that is wrong
        subprocess.CompletedProcess([], -9, b"", b""),
        subprocess.TimeoutExpired("git", 10),
        PermissionError(13, "secret"),
    ],
    ids=["ownership", "broken link", "killed", "time", "start"],
)
def test_git_that_gives_no_answer_is_a_warning(settings, monkeypatch, outcome):
    calls = []

    def fake(args, **kwargs):
        calls.append((args, kwargs))
        if isinstance(outcome, Exception):
            raise outcome
        return outcome

    monkeypatch.setattr(_machine, "_find_git", lambda path, avoid: "git")
    monkeypatch.setattr(_machine, "_run", fake)
    monkeypatch.setenv("GIT_DIR", "elsewhere")
    finding = one(settings, "git")
    assert finding.status == "warn"
    assert "could not be checked" in finding.detail
    assert "`git status`" in finding.detail
    assert "secret" not in finding.detail
    ((args, kwargs),) = calls
    assert args[args.index("ls-files") :][:3] == ["ls-files", "-z", "--"]
    assert [name.rpartition(")")[2] for name in args[-2:]] == ["config.toml", ".env"]
    assert "config" not in args
    assert kwargs["cwd"] == settings.source.parent
    assert kwargs["env"]["GIT_OPTIONAL_LOCKS"] == "0"
    assert kwargs["env"]["GIT_TERMINAL_PROMPT"] == "0"
    assert "GIT_DIR" not in kwargs["env"]


@needs_git
def test_a_repository_that_git_cannot_read_is_a_warning(repository):
    (repository / ".git" / "config").write_text("[broken\n", encoding="utf-8")
    finding = one(load_settings(), "git")
    assert finding.status == "warn"
    assert "could not be checked" in finding.detail


def test_a_fresh_folder_is_healthy_and_stays_as_it_was(empty_folder, enough_space):
    assert run("init", "--defaults").exit_code == 0
    before = sorted(empty_folder.rglob("*"))
    result = run("doctor", "--check")
    assert result.exit_code == 0, result.output
    assert sorted(empty_folder.rglob("*")) == before


@needs_git
def test_doctor_exits_0_when_git_gives_no_answer(repository, enough_space):
    (repository / ".git" / "config").write_text("[broken\n", encoding="utf-8")
    result = run("doctor", "--check")
    assert result.exit_code == 0, result.output
    assert "warn     git: could not be checked" in result.stdout


# A wrapper such as Git\\cmd\\git.exe: it starts the program that does the work, which inherits the output, and waits.
WRAPPER = """
import subprocess, sys, time
child = "import sys, time; open(sys.argv[1], 'w').close(); time.sleep(6); open(sys.argv[2], 'w').close()"
subprocess.Popen([sys.executable, "-c", child, *sys.argv[1:]]).wait()
"""


def test_the_time_limit_holds_and_no_process_is_left(settings, tmp_path, monkeypatch):
    began, ended = tmp_path / "began", tmp_path / "ended"
    real = subprocess.Popen

    def swap(args, *rest, **kwargs):
        if "ls-files" in args:
            args = [sys.executable, "-c", WRAPPER, str(began), str(ended)]
        return real(args, *rest, **kwargs)

    monkeypatch.setattr(_machine, "_find_git", lambda path, avoid: sys.executable)
    monkeypatch.setattr(_machine, "GIT_TIMEOUT_SECONDS", 3)
    monkeypatch.setattr(subprocess, "Popen", swap)
    start = time.monotonic()
    (finding,) = check_machine(settings, (check_git,))
    assert time.monotonic() - start < 5.5
    assert finding.status == "warn"
    assert "TimeoutExpired" in finding.detail
    assert began.exists()  # the child did run
    time.sleep(max(0, start + 9 - time.monotonic()))
    assert not ended.exists()  # and it was ended with the wrapper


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


# --- which git is run, and what it may do ---


@pytest.fixture
def two_folders(tmp_path, monkeypatch):
    """A working folder and, apart from it, the folder of the configuration file."""
    # With this variable Windows does not look in the current folder first, and the fault would not show here.
    monkeypatch.delenv("NoDefaultCurrentDirectoryInExePath", raising=False)
    work, conf = tmp_path / "work", tmp_path / "conf"
    work.mkdir()
    conf.mkdir()
    (conf / "config.toml").write_text(profile_text(), encoding="utf-8")
    monkeypatch.chdir(work)
    return work, conf, load_settings(conf / "config.toml")


@pytest.fixture
def started(monkeypatch):
    """Every program that is started, with its arguments; it still runs."""
    calls = []
    real = subprocess.Popen

    def spy(args, **kwargs):
        calls.append((args, kwargs))
        return real(args, **kwargs)

    monkeypatch.setattr(subprocess, "Popen", spy)
    return calls


def plant(folder, marker, names=("git", "git.bat", "git.cmd", "git.exe")):
    """Put programs named git into a folder; each that can run leaves ``marker`` behind."""
    for name in names:
        path = folder / name
        if name == "git":
            path.write_text(f'#!/bin/sh\necho ran > "{marker}"\n', encoding="utf-8")
        elif name == "git.exe":
            path.write_bytes(b"not a program")
        else:
            path.write_text(f'@echo ran> "{marker}"\n', encoding="utf-8")
        path.chmod(0o755)


ENTRIES = {
    "empty": "nothing" + os.pathsep,
    "dot": ".",
    "relative": "../conf",
    "current folder": "{work}",
    "configuration folder": "{conf}",
    "another spelling": "{work}/../conf",
}


@pytest.mark.parametrize("planted", [("git", "git.bat"), ("git", "git.bat", "git.cmd", "git.exe")], ids=["bat", "all"])
@pytest.mark.parametrize("entry", ENTRIES.values(), ids=ENTRIES.keys())
def test_a_git_planted_beside_the_project_is_never_run(two_folders, started, tmp_path, monkeypatch, entry, planted):
    work, conf, settings = two_folders
    marker = tmp_path / "marker"
    plant(work, marker, planted)
    plant(conf, marker, planted)
    monkeypatch.setenv("PATH", entry.format(work=work, conf=conf))
    finding = one(settings, "git")
    assert not marker.exists()
    assert not started
    assert (finding.status, finding.detail) == ("ok", "git is not installed")


def test_a_link_to_the_configuration_folder_is_rejected_too(two_folders, started, tmp_path, monkeypatch):
    _, conf, settings = two_folders
    if os.name == "nt":  # a junction needs no right of its own, as a link does
        importlib.import_module("_winapi").CreateJunction(str(conf), str(tmp_path / "link"))
    else:
        (tmp_path / "link").symlink_to(conf, target_is_directory=True)
    plant(conf, tmp_path / "marker")
    monkeypatch.setenv("PATH", str(tmp_path / "link"))
    assert one(settings, "git").detail == "git is not installed"
    assert not (tmp_path / "marker").exists()
    assert not started


@pytest.mark.skipif(os.name != "nt", reason="only Windows runs a batch file by its name")
def test_only_git_exe_is_accepted_on_windows(two_folders, started, tmp_path, monkeypatch):
    other = tmp_path / "other"
    other.mkdir()
    plant(other, tmp_path / "marker", ("git", "git.bat", "git.cmd"))
    monkeypatch.setenv("PATH", str(other))
    assert one(two_folders[2], "git").detail == "git is not installed"
    assert not started


@needs_git
def test_the_git_of_the_path_is_run_past_planted_ones(two_folders, started, tmp_path, monkeypatch):
    work, conf, settings = two_folders
    plant(work, tmp_path / "marker")
    plant(conf, tmp_path / "marker")
    real = str(Path(GIT or "git").parent)
    monkeypatch.setenv("PATH", os.pathsep.join(["", ".", str(conf), real]))
    assert one(settings, "git").status == "ok"
    assert not (tmp_path / "marker").exists()
    ((args, kwargs),) = started
    assert Path(args[0]).samefile(GIT or "git")
    assert kwargs["env"]["PATH"] == real  # git itself looks for programs in the same places only


@needs_git
def test_git_gets_no_variable_that_it_does_not_need(settings, started, monkeypatch):
    monkeypatch.setenv("EXCHANGE_API_SECRET", "hunter2")
    assert one(settings, "git").status == "ok"
    ((_, kwargs),) = started
    assert "hunter2" not in kwargs["env"].values()


@pytest.mark.skipif(os.name != "nt", reason="spellings of Windows")
@pytest.mark.parametrize("spelling", ["device", "share"])
def test_another_spelling_of_the_configuration_folder_is_rejected(
    two_folders, started, tmp_path, monkeypatch, spelling
):
    _, conf, settings = two_folders
    drive = str(conf)
    entry = f"\\\\?\\{drive}" if spelling == "device" else f"\\\\localhost\\{drive.replace(':', '$', 1)}"
    if not Path(entry).is_dir():
        pytest.skip("this machine has no such share")
    plant(conf, tmp_path / "marker")
    monkeypatch.setenv("PATH", entry)
    assert one(settings, "git").detail == "git is not installed"
    assert not started


@needs_git
def test_a_folder_that_cannot_be_compared_is_rejected(settings, started, monkeypatch):
    def cannot(self, other):
        raise OSError("no identity")

    monkeypatch.setattr(Path, "samefile", cannot)
    assert one(settings, "git").detail == "git is not installed"
    assert not started


def test_a_link_in_a_good_folder_that_leads_to_the_configuration_folder(two_folders, started, tmp_path, monkeypatch):
    _, conf, settings = two_folders
    other = tmp_path / "other"
    other.mkdir()
    name = "git.exe" if os.name == "nt" else "git"
    plant(conf, tmp_path / "marker", (name,))
    try:
        (other / name).symlink_to(conf / name)
    except OSError:  # Windows lets only some users make a link: then the answer of resolve stands for it
        plant(other, tmp_path / "marker", (name,))
        real = Path.resolve
        monkeypatch.setattr(
            Path, "resolve", lambda self, **kwargs: conf / name if self == other / name else real(self, **kwargs)
        )
    monkeypatch.setenv("PATH", str(other))
    assert one(settings, "git").detail == "git is not installed"
    assert not started


@needs_git
@pytest.mark.skipif(os.name != "nt", reason="only Windows takes a name in any case for the same file")
def test_a_tracked_file_is_found_in_any_case_on_windows(project):
    (project / ".ENV").write_text("K=hunter2\n", encoding="utf-8")
    (project / "config.toml").rename(project / "Config.toml")
    git(project, "init", "-q")
    git(project, "add", "-f", ".ENV", "Config.toml")
    finding = one(load_settings("config.toml"), "git")
    assert finding.status == "problem"
    assert '"Config.toml"' in finding.detail
    assert '".ENV"' in finding.detail


@needs_git
def test_the_file_monitor_of_the_repository_is_not_run(repository):
    # The other things that a repository can configure to run are out of the reach of `ls-files`: it writes no index,
    # so no hook runs, and it starts no pager when its output is not a terminal. The options stay as a second guard.
    marker = repository.parent / f"{repository.name}-marker"
    git(repository, "config", "core.fsmonitor", f'echo ran > "{marker.as_posix()}"')
    assert one(load_settings(), "git").status == "problem"
    assert not marker.exists()


@pytest.fixture
def partial_clone(repository):
    """A sparse index whose missing folder git fetches with the program that the repository names."""
    (repository / "kept").mkdir()
    (repository / "left").mkdir()
    for folder in ("kept", "left"):
        (repository / folder / "file").write_text(folder, encoding="utf-8")
    git(repository, "add", "kept", "left")
    git(repository, "-c", "user.name=test", "-c", "user.email=test@localhost", "commit", "-qm", "folders")
    git(repository, "sparse-checkout", "set", "--cone", "--sparse-index", "kept")
    command = [GIT or "git", "-C", str(repository), "rev-parse", "HEAD:left"]
    tree = subprocess.run(command, check=True, capture_output=True, text=True).stdout.strip()  # ruff: ignore[subprocess-without-shell-equals-true]
    missing = repository / ".git" / "objects" / tree[:2] / tree[2:]
    missing.chmod(0o644)
    missing.unlink()
    marker = repository.parent / f"{repository.name}-fetched"
    for key, value in (
        ("core.repositoryformatversion", "1"),
        ("extensions.partialClone", "origin"),
        ("remote.origin.promisor", "true"),
        ("remote.origin.url", "ssh://nowhere.invalid/x"),
        ("core.sshCommand", f'echo ran > "{marker.as_posix()}" #'),
    ):
        git(repository, "config", key, value)
    return marker


@needs_git
@pytest.mark.parametrize(
    ("removed", "fetched"),
    [
        ((), False),
        (("GIT_NO_LAZY_FETCH",), False),
        (("GIT_ALLOW_PROTOCOL",), False),
        (("GIT_NO_LAZY_FETCH", "GIT_ALLOW_PROTOCOL"), True),  # proves that the fetch can be reached
    ],
    ids=["both", "protocol alone", "no lazy fetch alone", "neither"],
)
def test_each_guard_against_a_fetch_holds_alone(partial_clone, monkeypatch, removed, fetched):
    real = subprocess.Popen

    def without(args, **kwargs):
        if "ls-files" in args:
            kwargs["env"] = {name: value for name, value in kwargs["env"].items() if name not in removed}
        return real(args, **kwargs)

    monkeypatch.setattr(subprocess, "Popen", without)
    check_machine(load_settings(), (check_git,))
    assert partial_clone.exists() is fetched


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


def test_an_empty_store_path_is_named(project):
    edit(project, 'store = "data/store"', 'store = ""')
    finding = one(load_settings(), "store")
    assert finding.status == "problem"
    assert "paths.store" in finding.detail
