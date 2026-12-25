"""Exception hierarchy: everything the package raises derives from :class:`CryptoQuantError`."""

__all__ = [
    "AmbiguousSpecError",
    "BackendError",
    "ConfigError",
    "ConfigExistsError",
    "ConfigMissingError",
    "CryptoQuantError",
    "DataArgumentError",
    "DataNotFoundError",
    "DependencyError",
    "ProviderDisabledError",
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


class ProviderDisabledError(ConfigError):
    """The user has not allowed a data provider: no table, enabled = false, or terms not accepted."""


class DependencyError(CryptoQuantError, ImportError):
    """An optional dependency (an extra such as ``stats``) is not installed."""


class DataArgumentError(CryptoQuantError, TypeError):
    """Data whose sources cannot be kept: in an option or in the function, or a value that cannot be copied."""


class DataNotFoundError(CryptoQuantError):
    """Stored data that a call names is absent."""


class SchemaError(CryptoQuantError):
    """Rows, a stamp or a record that do not fit: a wrong column, type or value, a duplicate key, a naive stamp."""


class StorageError(CryptoQuantError):
    """The disk refused.

    A write or a folder sync failed, a file or folder of the store cannot be read now, or an extra store is gone.
    """


class AmbiguousSpecError(CryptoQuantError):
    """A specification was asked without a date although the instrument has several."""
