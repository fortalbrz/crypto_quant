"""Shared fixtures."""

from __future__ import annotations

from pathlib import Path

import pytest
import requests.adapters
import typer.rich_utils
from requests.utils import select_proxy
from typer.testing import CliRunner, Result
from urllib3.util import parse_url

from crypto_quant.cli._app import app
from crypto_quant.config.loader import profile_text
from tests.table_samples import sample_bars


@pytest.fixture(autouse=True)
def _no_package_env(monkeypatch):
    """Tests never see the developer's CRYPTO_QUANT_* variables.

    With them set, a test would read, and could repair, the developer's real configuration file.
    """
    for name in ("CRYPTO_QUANT_CONFIG", "CRYPTO_QUANT_LIVE_ACCOUNT"):
        monkeypatch.delenv(name, raising=False)


@pytest.fixture(autouse=True)
def _no_forced_colour(monkeypatch):
    """Tests see plain output even where colour is forced (GitHub Actions, Jupyter, a developer's FORCE_COLOR)."""
    for name in ("FORCE_COLOR", "PY_COLORS", "GITHUB_ACTIONS"):
        monkeypatch.delenv(name, raising=False)
    # Typer reads these variables only once, at import.
    monkeypatch.setattr(typer.rich_utils, "FORCE_TERMINAL", None)


@pytest.fixture
def local_ports():
    """The ports on 127.0.0.1 of the servers that the test started; only these can be reached."""
    return set()


@pytest.fixture(autouse=True)
def blocked_requests(request, monkeypatch, local_ports):
    """A test without the mark ``live`` cannot send a request; the list holds the addresses that were tried.

    A server of the test itself can be reached: a request whose first hop, the proxy or else the host, is 127.0.0.1
    on a port of ``local_ports``. Any other port of this machine stays closed: a proxy there would lead anywhere.

    The sending raises, and the test fails at its end too, because the client of the providers swallows errors.

    Yields:
        The addresses that a test tried to reach.
    """
    blocked: list[str] = []
    if request.node.get_closest_marker("live"):
        yield blocked
        return

    real = requests.adapters.HTTPAdapter.send

    def send(adapter, prepared, *args, **kwargs):
        hop = parse_url(select_proxy(prepared.url, kwargs.get("proxies")) or prepared.url)
        if hop.host == "127.0.0.1" and hop.port in local_ports:
            return real(adapter, prepared, *args, **kwargs)
        blocked.append(prepared.url)
        raise AssertionError(f"a test without the mark live sent a request to {prepared.url}")

    monkeypatch.setattr(requests.adapters.HTTPAdapter, "send", send)
    yield blocked
    assert not blocked, f"a test without the mark live sent requests: {blocked}"


@pytest.fixture
def empty_folder(tmp_path, monkeypatch):
    """A temporary folder without a configuration file, set as the working folder."""
    monkeypatch.chdir(tmp_path)
    return tmp_path


@pytest.fixture
def project(empty_folder):
    """A temporary folder with the shipped profile as ``config.toml``, set as the working folder."""
    (empty_folder / "config.toml").write_text(profile_text(), encoding="utf-8")
    return empty_folder


@pytest.fixture
def bars():
    """Invented bars of two instruments over two months."""
    return sample_bars()


def run(*args: str, input: str | None = None) -> Result:
    """Run ``crypto-quant`` in this process; ``stdout`` and ``stderr`` of the result are apart.

    ``input`` is what the user types; None is a standard input that has already ended.
    """
    return CliRunner().invoke(app, list(args), input=input)


def edit(folder: Path, old: str, new: str) -> None:
    """Replace a text of the ``config.toml`` of a folder; the text must be there."""
    path = folder / "config.toml"
    text = path.read_text(encoding="utf-8")
    assert old in text
    path.write_text(text.replace(old, new), encoding="utf-8")
