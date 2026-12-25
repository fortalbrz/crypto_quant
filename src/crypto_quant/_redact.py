"""Take what can be a key out of a text of somebody else before it is shown (private)."""

from __future__ import annotations

import re
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from crypto_quant.config.secrets import Env

_URL = re.compile(r"""\b([a-z][a-z0-9+.-]*://)([^\s'"<>`]+)""", re.IGNORECASE)
# A path with a query and no host, as HTTP clients name what they asked for.
_PATH = re.compile(r"""(?<![^\s'"(=])(/[^\s'"<>`?#]*)[?#][^\s'"<>`]*""")


def redact_urls(text: str) -> str:
    """Remove the user, the password, the query and the fragment of each URL of a text."""
    return _PATH.sub(r"\1", _URL.sub(_bare, text))


def clean(text: str, env: Env | None = None) -> str:
    """The text of somebody else as it may be shown: without the values of ``env`` and the secrets of its URLs.

    The values go first, on the text as it is: a cut would leave the first part of a value that holds "?" or "@".
    """
    return redact_urls(env.redact(text) if env else text)


def _bare(url: re.Match[str]) -> str:
    rest = url[2]
    head = re.split(r"[?#]", rest, maxsplit=1)[0]
    if "@" in rest[len(head) :] and ":" in re.split(r"[/?#]", rest, maxsplit=1)[0]:
        # The "@" may end a password that holds "?" or "#", or stand in the query: nothing here is surely the host.
        return url[1] + "***"
    return url[1] + head.rpartition("@")[2]  # a path with "@" loses too much, which is the safe side
