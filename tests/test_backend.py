"""Tests for the CPU/GPU compute backend: deterministic fakes offline, plus a real-GPU parity check."""

from __future__ import annotations

import sys
from types import SimpleNamespace

import numpy as np
import pytest

from crypto_quant.backend import DEVICES, array_module, gpu_available, to_numpy
from crypto_quant.errors import BackendError, DependencyError

HAS_GPU = gpu_available()


def _fake_cupy(count: int) -> SimpleNamespace:
    return SimpleNamespace(cuda=SimpleNamespace(runtime=SimpleNamespace(getDeviceCount=lambda: count)))


def _no_driver() -> int:
    raise RuntimeError("cudaErrorInsufficientDriver")


@pytest.fixture
def no_cupy(monkeypatch):
    monkeypatch.setitem(sys.modules, "cupy", None)  # `import cupy` raises ModuleNotFoundError, as when not installed


@pytest.fixture
def no_card(monkeypatch):
    monkeypatch.setitem(sys.modules, "cupy", _fake_cupy(0))


@pytest.fixture
def no_driver(monkeypatch):
    fake = _fake_cupy(0)
    fake.cuda.runtime.getDeviceCount = _no_driver
    monkeypatch.setitem(sys.modules, "cupy", fake)


@pytest.fixture(params=['raise ImportError("DLL load failed")', "import a_missing_cupy_dependency"])
def broken_cupy(request, tmp_path, monkeypatch):
    """An installed CuPy that fails on import."""
    (tmp_path / "cupy").mkdir()
    (tmp_path / "cupy" / "__init__.py").write_text(request.param, encoding="utf-8")
    monkeypatch.delitem(sys.modules, "cupy", raising=False)
    monkeypatch.syspath_prepend(str(tmp_path))


def test_the_devices_are_cpu_and_cuda():
    assert DEVICES == ("cpu", "cuda")


def test_there_is_no_hidden_device_choice(monkeypatch):
    monkeypatch.setenv("CRYPTO_QUANT_DEVICE", "cuda")
    assert array_module("cpu") is np


def test_cpu_stays_cpu_with_a_usable_card(monkeypatch):
    monkeypatch.setitem(sys.modules, "cupy", _fake_cupy(1))
    assert array_module("cpu") is np


def test_cuda_returns_cupy_with_a_usable_card(monkeypatch):
    fake = _fake_cupy(1)
    monkeypatch.setitem(sys.modules, "cupy", fake)
    assert gpu_available()
    assert array_module("cuda") is fake


@pytest.mark.parametrize("name", ["auto", "gpu", "CUDA", ""])
def test_unknown_device_names_the_valid_ones(name):
    with pytest.raises(BackendError, match="cpu, cuda"):
        array_module(name)


def test_cuda_without_cupy_names_the_extra(no_cupy):
    assert not gpu_available()
    with pytest.raises(DependencyError, match="in the source checkout, run `uv sync --inexact --extra gpu`"):
        array_module("cuda")


def _assert_no_usable_cuda():
    assert not gpu_available()
    with pytest.raises(BackendError, match="no usable CUDA device"):
        array_module("cuda")


@pytest.mark.parametrize("machine", ["no_card", "no_driver"])
def test_cuda_without_a_usable_card(machine, request):
    request.getfixturevalue(machine)
    _assert_no_usable_cuda()


def test_cuda_with_a_cupy_that_fails_to_import(broken_cupy):
    _assert_no_usable_cuda()


def test_to_numpy_passes_host_data_through():
    a = np.arange(3.0)
    assert to_numpy(a) is a
    np.testing.assert_array_equal(to_numpy([1.0, 2.0]), [1.0, 2.0])


def test_to_numpy_copies_cupy_arrays():
    class FakeDeviceArray:
        def get(self) -> np.ndarray:
            return np.array([1.0, 2.0])

    FakeDeviceArray.__module__ = "cupy._core.core"
    np.testing.assert_array_equal(to_numpy(FakeDeviceArray()), [1.0, 2.0])


@pytest.mark.gpu
@pytest.mark.skipif(not HAS_GPU, reason="no usable CUDA device")
def test_real_gpu_matches_cpu():
    xp = array_module("cuda")
    assert xp is not np
    host = np.linspace(-3.0, 3.0, 10_001)
    result = to_numpy(xp.exp(xp.asarray(host)).cumsum())
    assert isinstance(result, np.ndarray)
    np.testing.assert_allclose(result, np.exp(host).cumsum(), rtol=1e-10)  # parallel scan changes summation order
