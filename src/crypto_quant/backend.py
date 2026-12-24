"""Compute backend: NumPy on the CPU, the reference, or CuPy on an NVIDIA GPU.

Numerical kernels take ``xp = array_module(device)`` and use only the NumPy API shared by both libraries, so one code
path runs on either device. The device is always the caller's argument; nothing here chooses it.
"""

from __future__ import annotations

import logging
from types import ModuleType
from typing import Any

import numpy as np

from crypto_quant.errors import BackendError, CryptoQuantError, DependencyError

__all__ = [
    "DEVICES",
    "array_module",
    "gpu_available",
    "to_numpy",
]

logger = logging.getLogger(__name__)

DEVICES = ("cpu", "cuda")
_NO_CUDA = "device 'cuda' requested but no usable CUDA device: check the card and an NVIDIA driver >= 580"


def _load_cupy() -> ModuleType:
    """Return CuPy once it has seen a CUDA device.

    Raises:
        DependencyError: CuPy is not installed.
        BackendError: CuPy is installed but fails to import, or finds no usable card or driver.
    """
    try:
        import cupy

        count = cupy.cuda.runtime.getDeviceCount()
    except ModuleNotFoundError as exc:
        if exc.name != "cupy":  # CuPy is there, something it needs is not
            raise BackendError(f"{_NO_CUDA} ({exc})") from exc
        msg = "device 'cuda' needs CuPy, which is not installed: in the source checkout, run "
        msg += "`uv sync --inexact --extra gpu`"
        raise DependencyError(msg) from exc
    except Exception as exc:  # CUDA libraries or driver missing or broken
        raise BackendError(f"{_NO_CUDA} ({type(exc).__name__}: {exc})") from exc
    if count < 1:
        raise BackendError(_NO_CUDA)
    return cupy


def gpu_available() -> bool:
    """Return True when CuPy imports and sees at least one CUDA device. Never raises."""
    try:
        _load_cupy()
    except CryptoQuantError as exc:
        logger.debug("GPU unavailable: %s", exc)
        return False
    return True


def array_module(device: str) -> ModuleType:
    """Return the array namespace to compute with.

    ``"cuda"`` raises :class:`DependencyError` while CuPy is not installed.

    Args:
        device: ``"cpu"`` or ``"cuda"``.

    Returns:
        The ``numpy`` module for ``"cpu"``, the ``cupy`` module for ``"cuda"``.

    Raises:
        BackendError: unknown device name, or ``"cuda"`` with CuPy installed but no usable card or driver.
    """
    if device not in DEVICES:
        msg = f"unknown device {device!r}; expected one of {', '.join(DEVICES)}"
        raise BackendError(msg)
    return np if device == "cpu" else _load_cupy()


def to_numpy(array: Any) -> np.ndarray:
    """Return ``array`` as a host NumPy array (copies CuPy device arrays; anything else goes through ``np.asarray``)."""
    if type(array).__module__.partition(".")[0] == "cupy":
        return array.get()
    return np.asarray(array)
