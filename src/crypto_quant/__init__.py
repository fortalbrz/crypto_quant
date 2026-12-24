"""Crypto quant toolkit: market data, signals, backtests, risk and guarded execution."""

from crypto_quant.errors import (
    BackendError,
    ConfigError,
    ConfigMissingError,
    CryptoQuantError,
    DataNotFoundError,
    DependencyError,
)

__all__ = [
    "BackendError",
    "ConfigError",
    "ConfigMissingError",
    "CryptoQuantError",
    "DataNotFoundError",
    "DependencyError",
]
__version__ = "0.1.0.dev0"
