r"""Take what can be a key out of a text of somebody else before it is shown (private).

A text is decoded round by round until nothing is left to decode, and a value is searched in it after each round.
However often a client escaped a value, after as many rounds it stands there as it is. A value that itself holds what
looks like an escape is searched decoded too, and each value also by its letters and digits alone, whatever became of
its signs.

Everything is searched in the text as it is. What is found is removed in one step, so nothing is searched in a text that
was already changed, and no order of the searches matters.
"""

from __future__ import annotations

import html
import re
from collections.abc import Iterable, Iterator, Sequence
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from crypto_quant.config.secrets import Env

_SHOWN = 4000  # characters of a text that are shown at most
_READ = 2 * _SHOWN  # and read, so that what begins in the part that is shown is found whole
_PIECE = 250  # a longer value is searched in pieces, which fit in what is read more even if each sign has 16 characters
_SHORTEST = 6  # a shorter value would take ordinary words out of a text, and is no key
_LEAST = (4, _SHORTEST)  # with all signs and with letters and digits only; decoded, a value has lost its backslashes
_ROUNDS = 10  # of decoding; four times JSON is one, each time percent-encoded is one more
_HIDDEN = "(this message is hidden: it could not be searched for secrets)"

_CODED = re.compile(  # H is a hexadecimal digit
    r"""
    \\+ (?: x(HH) | u([Dd][89ABab]HH)\\+u([Dd][C-Fc-f]HH) | u(HHHH) | U(000HHHHH|0010HHHH)
            | (?P<sign>[nrtbf]) )?  # after any number of backslashes
    | (?P<percent> %[C-Fc-f]H (?: %[89ABab]H ){1,3} | %HH )  # a character of UTF-8, or a byte
    | &(?: \#\d{1,7} | \#xH{1,6} | quot | apos | lt | gt | amp );
    """.replace("H", "[0-9A-Fa-f]"),
    re.VERBOSE,
)
_WRITTEN: dict[str, str] = dict(zip("nrtbf", "\n\r\t\b\f", strict=True))
# A line break is searched as the "n" of its escape. Then a value that follows a backslash, as in C:\name, keeps its
# first letter. A blank in a query can be a "+".
_SIGNS = str.maketrans("\n\r\t\b\f+", "nrtbf ")

# "://", also with escaped slashes, and the quote before its scheme.
_URL = re.compile(r"('[A-Za-z0-9+.-]{1,20})?:\\*/\\*/")
# The quote before a possible path, the path, and the sign of a query: HTTP clients name a request without its host.
_PATH = re.compile(r"""('?)([^\s'"<>`?#]+)([?#])?""")
_STOP = re.compile(r"""[\s"<>`]""")  # a quote "'" may stand in a user, a password and a query (RFC 3986)
_CLOSING = re.compile(r"'(?=[,:;)\]}]|\Z)")

type _Reading = tuple[str, Sequence[int], Sequence[int]]  # characters, and where each starts and ends in the text
type _Span = tuple[int, int, bool]  # start, end, whether "***" is written in its place
type Needles = tuple[frozenset[str], ...]  # what to search with all signs, and with letters and digits only


def clean(text: str, env: Env | None = None, *, urls: bool = True) -> str:
    """The text of somebody else as it may be shown; it never raises.

    Removed: the values of ``env``, which become "***", and, with ``urls``, of each URL the user with the password, the
    query and the fragment. Of a long text only the start is shown. A text is cleaned once, where it leaves the package.
    """
    try:
        read = text[:_READ]
        spans = list(_value_spans(read, env._needles())) if env else []
        if urls:
            # A value can hold what ends a URL, so the URLs are searched with the values taken as plain letters too.
            letters = list(read)
            for start, end, _ in spans:
                letters[start:end] = "x" * (end - start)
            spans += [*_url_spans(read), *_url_spans("".join(letters))]
        shown = _without(read[:_SHOWN], spans)
        shown = shown.encode("utf-8", "replace").decode()  # a lone surrogate cannot be stored or written
        left = len(text) - _SHOWN
        return shown if left <= 0 else f"{shown} [{left:,} more characters are not shown]"
    except Exception:  # an error of the filter can hold the text
        return _HIDDEN


def needles(values: Iterable[str]) -> Needles:
    """What to search for these values; made once for many texts."""
    found: tuple[set[str], ...] = tuple(set() for _ in _LEAST)
    for value in values:
        if len(value) < _SHORTEST:
            continue
        as_it_is, *decoded = _rounds(value)
        for reading in (as_it_is, *decoded[-1:]):
            for (needle, _, _), least, known in zip(_both(reading), _LEAST, found, strict=True):
                if len(needle) >= least:
                    known.add(needle[-_PIECE:])
                    known.update(needle[at : at + _PIECE] for at in range(0, len(needle) - _PIECE, _PIECE))
    return tuple(map(frozenset, found))


def _rounds(text: str) -> Iterator[_Reading]:
    """A text as it is and after each round of decoding. A character keeps the place of the escape that it came from."""
    starts, ends = list(range(len(text))), list(range(1, len(text) + 1))
    yield text, starts, ends
    for _ in range(_ROUNDS):
        parts: list[str] = []
        first: list[int] = []
        last: list[int] = []
        at = 0
        for found in _CODED.finditer(text):
            start, end = found.span()
            sign = _decoded(found)
            parts += [text[at:start], sign]
            first += starts[at:start] + [starts[start]] * len(sign)
            last += ends[at:start] + [ends[end - 1]] * len(sign)
            at = end
        if not at:
            return
        text = "".join([*parts, text[at:]])
        starts, ends = first + starts[at:], last + ends[at:]
        yield text, starts, ends


def _decoded(found: re.Match[str]) -> str:
    """What an escape stands for; nothing for backslashes that stand before another sign."""
    if found["sign"]:
        return _WRITTEN[found["sign"]]
    if found["percent"]:
        return bytes.fromhex(found["percent"].replace("%", "")).decode("utf-8", "replace")
    if found[0].startswith("&"):
        return html.unescape(found[0])
    signs = "".join(chr(int(code, 16)) for code in found.groups() if code)
    return signs.encode("utf-16", "surrogatepass").decode("utf-16", "surrogatepass")  # JSON writes an emoji as two


def _both(reading: _Reading) -> tuple[_Reading, _Reading]:
    """A reading with all its signs, and with its ASCII letters and digits only."""
    text, starts, ends = reading
    kept = [at for at, sign in enumerate(text) if sign.isascii() and sign.isalnum()]
    letters = "".join(text[at] for at in kept)
    return (text.translate(_SIGNS), starts, ends), (letters, [starts[at] for at in kept], [ends[at] for at in kept])


def _value_spans(text: str, known: Needles) -> Iterator[_Span]:
    for reading in _rounds(text):
        for (signs, starts, ends), wanted in zip(_both(reading), known, strict=True):
            for needle in wanted:
                at = signs.find(needle)
                while at >= 0:
                    yield starts[at], ends[at + len(needle) - 1], True
                    at = signs.find(needle, at + 1)  # occurrences that overlap are found too


def _without(text: str, spans: Iterable[_Span]) -> str:
    """The text without the spans; those that overlap or touch are one."""
    joined: list[_Span] = []
    for start, end, shown in sorted(span for span in spans if span[0] < min(span[1], len(text))):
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
        start = url.end()
        end = _end(text, start, quoted=bool(url[1]))
        rest = text[start:end]
        authority, query = _first(rest, r"[/?#]"), _first(rest, r"[?#]")
        later = "@" in rest[query:] or end == _READ  # of a longer text it is not known
        if later and (":" in rest[:authority] or authority == len(rest)):
            # The "@" may end a password that holds "?" or "#", or stand in the query: nothing here is surely the host.
            yield start, end, True
        else:
            yield start, start + rest.rfind("@", 0, query) + 1, False  # a path with "@" loses too much, the safe side
            yield start + query, end, False
    end = 0
    for path in _PATH.finditer(text):
        start = path.end(2)
        if start >= end and path[3] and (path[2].startswith("/") or "(/" in path[2] or "=/" in path[2]):
            end = _end(text, start, quoted=bool(path[1]))
            yield start, end, False


def _end(text: str, start: int, *, quoted: bool) -> int:
    """Where a URL ends that goes on at ``start``; one in quotes "'" ends at the quote that closes them."""
    stop = _STOP.search(text, start)
    end = stop.start() if stop else len(text)
    closing = _CLOSING.search(text, start, end) if quoted else None
    if closing and "@" not in text[closing.end() : end]:  # else the quote may stand in a password
        return closing.start()
    return end


def _first(text: str, signs: str) -> int:
    found = re.search(signs, text)
    return found.start() if found else len(text)
