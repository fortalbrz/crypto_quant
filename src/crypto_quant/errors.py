"""Exception hierarchy: everything the package raises derives from :class:`CryptoQuantError`."""

__all__ = [
    "AmbiguousSpecError",
    "BackendError",
    "ConfigError",
    "ConfigExistsError",
    "ConfigMissingError",
    "CryptoQuantError",
    "DataNotFoundError",
    "DependencyError",
    "SchemaError",
    "StorageError",
]


class CryptoQuantError(Exception):
    """Base class of every error raised by crypto-quant."""


class BackendError(CryptoQuantError):
    """Invalid compute-device choice, or a GPU was required but none is usable."""


class ConfigError(CryptoQuantError):
    """Invalid configuration: an unreadable file, a missing or unknown key, or a value out of range."""


class ConfigMissingError(ConfigError):
    """The configuration file does not exist."""


class ConfigExistsError(ConfigError):
    """Something is already where a new file would be written; it is never overwritten."""


class DependencyError(CryptoQuantError, ImportError):
    """An optional dependency (an extra such as ``stats``) is not installed."""


class DataNotFoundError(CryptoQuantError):
    """Stored data that a call names is absent."""


class SchemaError(CryptoQuantError):
    """Rows or a stamp that do not fit: a wrong column or type, a duplicate key, a stamp without a time zone."""


class StorageError(CryptoQuantError):
    """A write to the store failed; nothing was left behind."""


class AmbiguousSpecError(CryptoQuantError):
    """A specification was asked without a date although the instrument has several."""
