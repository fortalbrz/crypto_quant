"""Take what can be a key out of a text of somebody else before it is shown (private).

Everything is searched in the text as it is. What is found is removed in one step, so nothing is searched in a text that
was already changed, and no order of the searches matters.
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterable, Iterator
from itertools import groupby
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from crypto_quant.config.secrets import Env

# A quote "'" may stand in a user, a password and a query (RFC 3986), so it does not end a URL.
_URL = re.compile(r"""\b[a-z][a-z0-9+.-]*://([^\s"<>`]+)""", re.IGNORECASE)
# A path with a query and no host, as HTTP clients name what they asked for.
_PATH = re.compile(r"""(?<![^\s'"(=])(/[^\s'"<>`?#]*)[?#][^\s"<>`]*""")
_SHORTEST = 6  # a shorter value would take ordinary words out of a text, and is no key

type _Span = tuple[int, int, bool]  # start, end, whether "***" is written in its place


def clean(text: str, env: Env | None = None) -> str:
    """The text of somebody else as it may be shown.

    Removed: the values of ``env``, which become "***", and of each URL the user with the password, the query and the
    fragment. A text is cleaned once, where it leaves the package.
    """
    values = list(value_spans(text, env._values())) if env else []
    # A value can hold what ends a URL, so the URLs are searched with the values taken as plain letters too.
    letters = list(text)
    for start, end, _ in values:
        letters[start:end] = "x" * (end - start)
    return without(text, [*values, *_url_spans(text), *_url_spans("".join(letters))])


def value_spans(text: str, values: Iterable[str]) -> Iterator[_Span]:
    """Where a text holds one of the values, in whatever way it is written."""
    for value in values:
        if len(value) >= _SHORTEST:
            # Looked ahead, so that occurrences that overlap are all found.
            for found in re.finditer(f"(?=({_pattern(value)}))", text):
                yield found.start(), found.end(1), True


def without(text: str, spans: Iterable[_Span]) -> str:
    """The text without the spans; those that overlap or touch are one."""
    joined: list[_Span] = []
    for start, end, shown in sorted(span for span in spans if span[0] < span[1]):
        if joined and start <= joined[-1][1]:
            first, last, before = joined[-1]
            joined[-1] = first, max(last, end), before or shown
        else:
            joined.append((start, end, shown))
    parts, at = [], 0
    for start, end, shown in joined:
        parts += [text[at:start], "***" if shown else ""]
        at = end
    return "".join([*parts, text[at:]])


def _url_spans(text: str) -> Iterator[_Span]:
    for url in _URL.finditer(text):
        start, end = url.span(1)
        rest = url[1]
        query = _first(rest, "[?#]")
        if "@" in rest[query:] and ":" in rest[: _first(rest, "[/?#]")]:
            # The "@" may end a password that holds "?" or "#", or stand in the query: nothing here is surely the host.
            yield start, end, True
        else:
            yield start, start + rest.rfind("@", 0, query) + 1, False  # a path with "@" loses too much, the safe side
            yield start + query, end, False
    for path in _PATH.finditer(text):
        yield path.end(1), path.end(), False


def _first(text: str, signs: str) -> int:
    found = re.search(signs, text)
    return found.start() if found else len(text)


def _escaped(text: str) -> set[str]:
    """A text as it stands inside ``repr`` and JSON."""
    return {
        repr(text)[1:-1],
        repr(text + "'\"")[1:-4],  # with both quotes in the whole text, repr escapes "'"
        ascii(text)[1:-1],
        json.dumps(text)[1:-1],
        json.dumps(text, ensure_ascii=False)[1:-1],
    }


def _character(sign: str) -> str:
    """A pattern for one character: plain, percent-encoded, or escaped once or twice."""
    once = _escaped(sign) | ({"\\" + sign} if sign in "'\"/" else set())
    forms = {sign, *once, *(form for inner in once for form in _escaped(inner))}
    if sign == " ":
        forms.add("+")
    percent = "".join(f"%{byte:02X}" for byte in sign.encode("utf-8", "surrogatepass"))
    patterns = [re.escape(form) for form in sorted(forms, key=len, reverse=True)]
    return "(?:" + "|".join([f"(?i:{percent})", *patterns]) + ")"


def _pattern(value: str) -> str:
    parts = []
    for sign, run in groupby(value):
        count = len(list(run))
        if sign == "\\":
            # One, two or four for each, taken as one run: choices for each would take exponential time.
            parts.append(rf"(?:\\|(?i:%5C)){{{count},{4 * count}}}")
        else:
            parts.append(_character(sign) * count)
    return "".join(parts)
