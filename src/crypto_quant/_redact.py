"""Take what can be a key out of a text of somebody else before it is shown (private)."""

from __future__ import annotations

import re

_URL = re.compile(r"""\b([a-z][a-z0-9+.-]*://)([^\s'"<>`]+)""", re.IGNORECASE)
# A path with a query and no host, as HTTP clients name what they asked for.
_PATH = re.compile(r"""(?<![^\s'"(=])(/[^\s'"<>`?#]*)[?#][^\s'"<>`]*""")


def redact_urls(text: str) -> str:
    """Remove the user, the password, the query and the fragment of each URL of a text."""
    return _PATH.sub(r"\1", _URL.sub(_bare, text))


def _bare(url: re.Match[str]) -> str:
    rest = url[2]
    host = re.split(r"[/?#]", rest, maxsplit=1)[0]
    _, colon, port = host.partition(":")
    if "@" in host:
        rest = rest[host.rindex("@") + 1 :]
    elif colon and not port.isdigit():  # no port: a password that holds "/", "?" or "#"
        _, at, after = rest.partition("@")
        rest = after if at else rest
    return url[1] + re.split(r"[?#]", rest, maxsplit=1)[0]
