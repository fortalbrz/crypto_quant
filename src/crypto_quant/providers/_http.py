"""The HTTP client of the providers (private, design 7.1). A failed request is a reason, never an exception.

What it says about a request, in ``Fetched.detail`` and in the log, is the host, the path and what happened: never the
parameters, and never the message of an exception. Only for an exception that is no fault of the network, which is a
mistake of a program, a DEBUG line holds the traceback, through ``clean``.

A try ends within five minutes, redirects included, and a body after 256 MB. The time is that of ``timer``, which
counts seconds that pass and which nobody can set, not that of the clock. After four minutes the connections of the try
are cut (``_limit``), whatever is being read; the last minute is the read timeout, which alone ends a read from a silent
peer on Windows.

Not bounded by the five minutes: the name look-up, as long as the system takes, and the TCP connect, 5 s for each
address of the host; a try that spends more than five minutes there ends right after. A session with its own adapter for
https cannot be cut: its tries are only looked at between two reads.
"""

from __future__ import annotations

import hashlib
import json
import logging
import re
import threading
import time
import traceback
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from email.utils import parsedate_to_datetime
from http.cookiejar import DefaultCookiePolicy
from typing import Any
from urllib.parse import urljoin

import requests
from requests.adapters import HTTPAdapter
from urllib3.exceptions import HTTPError, NameResolutionError
from urllib3.util import parse_url

from crypto_quant import __version__
from crypto_quant._redact import clean
from crypto_quant.models import Clock, Download, GapReason
from crypto_quant.providers._limit import Adapter, Watch

_log = logging.getLogger(__name__)

_TIMEOUT = (5.0, 60.0)  # seconds to connect and to read
_BACKOFF = (1.0, 2.0, 4.0)  # seconds before each further try after a server error or a fault
_WAIT = 10.0  # seconds after a 429 or 418 that does not say how long
_LONGEST = 120.0  # seconds; a longer wait is a gap
_LIMITED = 5  # calls that end in a 429 or 418
_REDIRECTS = 3
_MOVED = (301, 302, 303, 307, 308)
_GEO = (403, 451)
_RATE = (418, 429)
_TRY = 300.0  # seconds that a try may take in all
_CUT = _TRY - _TIMEOUT[1]  # seconds after which a try is cut, as a read that waits then may take the rest
_LARGEST = 256 * 1024 * 1024  # bytes of a body, unpacked
_PIECE = 64 * 1024  # bytes read at once
_NETWORK = (OSError, HTTPError)  # what requests and urllib3 raise; the errors of requests are OSErrors


class _SlowError(TimeoutError):
    pass


class _LargeError(Exception):
    pass


class _HeldError(Exception):
    def __init__(self, seconds: float) -> None:
        self.seconds = seconds


@dataclass(frozen=True)
class Fetched:
    """What one request gave."""

    payload: Any | None  # None exactly when reason is set
    reason: GapReason | None
    detail: str
    received_at: datetime
    download: Download | None  # rows = 0; the provider sets it
    status: int | None  # None when no answer came
    error_body: Any | None  # the JSON of a 4xx answer
    unknown_host: bool  # the name could not be resolved; also when the name server or the network here is down


class Http:
    """GET requests for JSON, at a limited pace and with further tries. Threads may share one.

    A wait that a venue asks for with a 429 or 418 holds for all calls of all threads. Until it has passed, a call gives
    a "rate_limit" gap without a request, unless a call is about to try again and the wait is at most two minutes: then
    the others wait with it.
    """

    def __init__(
        self,
        clock: Clock,
        *,
        per_second: float = 5.0,
        session: requests.Session | None = None,
        sleep: Callable[[float], None] = time.sleep,
        terms_version: str = "",
        timer: Callable[[], float] = time.monotonic,
    ) -> None:
        """Hold the pace of ``per_second`` requests over all calls.

        Args:
            clock: Where the time comes from.
            per_second: Requests in a second at most.
            session: Sends the requests; it stops keeping cookies, and the adapter of ``requests`` for https is replaced
                by one whose connections can be cut. It must not have hooks that raise, nor retries in an adapter, which
                would be neither paced nor counted.
            sleep: Waits.
            terms_version: Of the terms under which the data is fetched.
            timer: Seconds that pass, from any start.

        Raises:
            ValueError: ``per_second`` is not above zero.
        """
        if not per_second > 0:
            raise ValueError(f"per_second must be above zero: {per_second}")
        self.clock = clock
        self.session = requests.Session() if session is None else session
        self.session.cookies.set_policy(DefaultCookiePolicy(allowed_domains=()))
        if type(self.session.get_adapter("https://")) is HTTPAdapter:  # another one is the caller's choice
            self.session.mount("https://", Adapter())
        self._interval = 1 / per_second
        self._sleep = sleep
        self._terms_version = terms_version
        self._timer = timer
        self._lock = threading.Lock()  # one request at a time waits for its turn
        self._sent: datetime | None = None
        self._state = threading.Lock()  # for the wait of the venue; never held while sleeping
        self._wait: tuple[datetime, float, float] | None = None  # when it was asked, on clock and timer, and seconds
        self._closed = False  # nobody is about to try again

    def get_json(self, url: str, params: Mapping[str, str | int] | None = None) -> Fetched:
        """Ask for the JSON at an https address.

        Only a mistake of the caller raises: a ``TypeError`` for a wrong type, a ``ValueError`` for an address that is
        not an https address.

        Args:
            url: The address.
            params: The parameters of the query.

        Returns:
            The payload, or the reason why there is none.
        """
        _check(url, params)
        faults = limited = 0
        while True:
            fetched, again, retry_after = self._try(url, params)
            if fetched.reason is None:
                return fetched
            wait = None
            if fetched.status in _RATE:
                limited += 1
                asked = _retry_after(retry_after, self.clock.now())
                asked = _WAIT if asked is None else asked
                waits = limited < _LIMITED and asked <= _LONGEST
                self._hold(asked, closed=not waits)
                if waits:
                    wait = asked  # waited for before the next request, as every call does
            elif again and faults < len(_BACKOFF):
                asked = _retry_after(retry_after, self.clock.now()) if fetched.status == 503 else None
                if asked is None:
                    wait = _BACKOFF[faults]
                elif asked <= _LONGEST:
                    wait = asked
                faults += 1
            if wait is None:
                _log.warning("request failed: %s", fetched.detail)
                return fetched
            _log.info("trying again in %g s: %s", wait, fetched.detail)
            if wait > 0 and fetched.status not in _RATE:
                self._sleep(wait)

    def _try(self, url: str, params: Mapping[str, str | int] | None) -> tuple[Fetched, bool, str | None]:
        """One try: what it gave, whether it may be tried again as a fault, and the ``Retry-After`` of the answer."""
        watch = Watch(self._timer, _CUT)
        try:
            try:
                response, headers_cut = self._get(url, params, watch)
                with response:  # closes it, whatever happens
                    return self._read(response, watch, headers_cut=headers_cut)
            finally:
                watch.close()
        except _HeldError as held:
            until = self.clock.now() + timedelta(seconds=min(held.seconds, 1e9))
            return (
                self._gap("rate_limit", url, f"rate limited until {until.isoformat(timespec='seconds')}"),
                False,
                None,
            )
        except Exception as exc:  # whatever requests and urllib3 raise
            status = watch.status if watch.cut else None  # a cut in the headers ends like this too
            if status is None or status == 200:
                return (*self._fault(url, exc, status=status, late=watch.cut), None)
            gap = self._gap(_reason(status), url, f"status {status}, the answer took too long", status=status)
            return gap, status >= 500 or status < 400, None

    def _get(self, url: str, params: Mapping[str, str | int] | None, watch: Watch) -> tuple[requests.Response, bool]:
        """Send, and follow the redirects that stay on the host; another one is the answer.

        Returns:
            The answer, its body not yet read, and whether the connection was cut before its headers were there.
        """
        redirects = 0
        while True:
            self._turn()
            if watch.started is None:
                watch.started = self._timer()
            elif watch.late():
                raise _SlowError
            moved: list[str] = []
            watch.status = None

            def set_aside(response: requests.Response, moved: list[str] = moved, **_: object) -> None:
                # With a Location, requests reads the whole body of a redirect before it gives the answer.
                moved.append(response.headers.pop("Location", ""))

            with watch:  # the connections of this thread are cut when the time is over
                response = self.session.get(
                    url,
                    params=params,
                    headers={"User-Agent": f"crypto-quant/{__version__}"},
                    auth=_no_auth,
                    timeout=_TIMEOUT,
                    allow_redirects=False,  # so another host gets no request at all
                    stream=True,  # the status is known before the body is read
                    hooks={"response": [*self.session.hooks.get("response", []), set_aside]},
                )
            headers_cut = watch.cut  # then they may have ended early
            location = moved[-1] if moved else ""
            moves = response.status_code in _MOVED and location and redirects < _REDIRECTS and not headers_cut
            if not moves:
                return response, headers_cut
            try:
                target = urljoin(response.url, location)
                if not _same_host(response.url, target):
                    return response, headers_cut
            except ValueError:  # an address that cannot be read is not followed
                return response, headers_cut
            response.close()
            url, params, redirects = target, None, redirects + 1

    def _turn(self) -> None:
        """Wait until a request may be sent: for the pace, and for a wait that the venue asked for.

        Raises:
            _HeldError: The venue is not to be asked yet, and no call is about to.
        """
        while True:
            left, closed = self._left()
            if left:
                if closed or left > _LONGEST:
                    raise _HeldError(left)
                self._sleep(left)
                continue
            with self._lock:
                if self._sent is not None:
                    since = (self.clock.now() - self._sent).total_seconds()
                    wait = min(self._interval - since, self._interval)  # the clock may have jumped back
                    if wait > 0:
                        self._sleep(wait)
                if not self._left()[0]:  # a 429 may have come while this one waited
                    self._sent = self.clock.now()
                    return

    def _left(self) -> tuple[float, bool]:
        """The seconds that the venue's wait still runs, and whether no call is about to try again."""
        with self._state:
            return self._remaining(), self._closed

    def _remaining(self) -> float:
        if self._wait is None:
            return 0.0
        asked_at, started, asked = self._wait
        # The later of clock and timer: a clock that is set back cannot make the wait longer than asked.
        left = asked - max((self.clock.now() - asked_at).total_seconds(), self._timer() - started)
        return left if left >= 0.001 else 0.0

    def _hold(self, seconds: float, *, closed: bool) -> None:
        with self._state:
            left = self._remaining()
            self._closed = closed or (left > 0 and self._closed)
            if seconds >= left:  # a shorter wait does not end a longer one
                self._wait = (self.clock.now(), self._timer(), seconds)

    def _read(
        self, response: requests.Response, watch: Watch, *, headers_cut: bool
    ) -> tuple[Fetched, bool, str | None]:
        status, url = response.status_code, response.url
        retry_after = None if headers_cut else response.headers.get("Retry-After")  # it may be cut short
        body = bytearray()  # stays empty when it is not needed or cannot be read
        slow = headers_cut
        if status == 200 or 400 <= status < 500:  # of the others nothing is used
            try:
                body = self._body(response, watch)
            except Exception as exc:
                if status == 200:
                    return (*self._fault(url, exc, status=status, late=watch.cut), retry_after)
                slow = watch.cut or isinstance(exc, _SlowError)
                if not slow:
                    self._trace(exc)  # it costs only the error of the venue
            else:
                # A cut looks like the end of an answer that does not say its length; one that does, and is all there,
                # was complete before.
                framed = response.raw.chunked or response.raw.length_remaining is not None
                slow = watch.cut and not (framed and body)
                body = bytearray() if slow else body
        if slow and status == 200:
            return (*self._fault(url, _SlowError(), status=status), retry_after)
        received_at = self.clock.now()
        if status != 200:
            error_body = _json(body) if 400 <= status < 500 else None
            happened = f"status {status}, the answer took too long" if slow else f"status {status}"
            gap = self._gap(
                _reason(status), url, happened, status=status, error_body=error_body, received_at=received_at
            )
            return gap, status >= 500 or (slow and status < 400), retry_after
        download = None
        if body:
            sha256 = hashlib.sha256(body).hexdigest()
            download = Download(_address(url), received_at, len(body), sha256, self._terms_version, 0)
        payload = _json(body)
        if payload is None:
            happened = "status 200 without JSON"
            gap = self._gap("error", url, happened, status=status, download=download, received_at=received_at)
            return gap, True, retry_after
        return Fetched(payload, None, "", received_at, download, status, None, False), False, retry_after

    def _body(self, response: requests.Response, watch: Watch) -> bytearray:
        """Read the body in pieces, its transport encoding undone, within the limits of time and size."""
        body = bytearray()
        while True:
            if not watch.holds and watch.late():  # nothing to cut: the time is looked at here
                raise _SlowError
            piece = response.raw.read1(_PIECE, decode_content=True)  # gives what one read of the socket brings
            if not piece:
                return body
            body += piece
            if len(body) > _LARGEST:
                raise _LargeError

    def _fault(
        self, url: str, exc: Exception, *, status: int | None = None, late: bool = False
    ) -> tuple[Fetched, bool]:
        """The gap of an exception, and whether to try again; ``late`` when the connection was cut."""
        happened, again = type(exc).__name__, isinstance(exc, _NETWORK)
        if isinstance(exc, _LargeError):
            happened = "the body is too large"
        elif late or isinstance(exc, _SlowError):  # not what the cut happens to cause
            happened, again = "the answer took too long", True
        else:
            self._trace(exc)
        return self._gap("error", url, happened, status=status, unknown_host=_unresolved(exc)), again

    def _trace(self, exc: Exception) -> None:
        """Log where an exception comes from that is no fault of the network."""
        if not isinstance(exc, _NETWORK):
            _log.debug("%s", clean("".join(traceback.format_exception(exc, limit=-6))))

    def _gap(
        self,
        reason: GapReason,
        url: str,
        happened: str,
        *,
        status: int | None = None,
        download: Download | None = None,
        error_body: Any | None = None,
        unknown_host: bool = False,
        received_at: datetime | None = None,  # None: now, for a try that left no body
    ) -> Fetched:
        detail = clean(f"{_address(url).removeprefix('https://')}: {happened}")
        received_at = received_at or self.clock.now()
        return Fetched(None, reason, detail, received_at, download, status, error_body, unknown_host)


def _check(url: str, params: Mapping[str, str | int] | None) -> None:
    """Refuse what only a mistake of the caller can give."""
    if not isinstance(url, str):
        raise TypeError(f"an address is a text, not {type(url).__name__}")
    parts = parse_url(url)  # raises a ValueError
    if parts.scheme != "https" or not parts.host:
        raise ValueError("not an https address")
    if params is None:
        return
    if not isinstance(params, Mapping):
        raise TypeError(f"parameters are a mapping, not {type(params).__name__}")
    for name, value in params.items():
        if not isinstance(name, str) or not isinstance(value, str | int) or isinstance(value, bool):
            raise TypeError(f"a parameter is a text with a text or an integer: {type(name).__name__}")


def _reason(status: int) -> GapReason:
    """Why an answer that is no 200 is a gap."""
    return "geo" if status in _GEO else "rate_limit" if status in _RATE else "error"


def _no_auth(request: requests.PreparedRequest) -> requests.PreparedRequest:
    """Add nothing. Without an auth of its own, ``requests`` sends the password of a ``.netrc`` file."""
    return request


def _address(url: str) -> str:
    """The address without user, password, parameters and fragment."""
    parts = parse_url(url)
    port = f":{parts.port}" if parts.port not in {None, 443} else ""
    return f"https://{parts.host}{port}{parts.path or ''}"


def _same_host(url: str, target: str) -> bool:
    """Whether ``target`` is on the host of ``url``, over https; read as ``requests`` reads an address it sends."""
    old, new = parse_url(url), parse_url(target)
    return new.scheme == "https" and (new.host, new.port or 443) == (old.host, old.port or 443)


def _json(body: bytes | bytearray) -> Any | None:
    """The value of a body; None when it is no JSON."""
    try:
        return json.loads(body, parse_constant=_not_json)
    except (ValueError, RecursionError):
        return None


def _not_json(constant: str) -> None:
    raise ValueError(f"{constant} is not JSON")


def _retry_after(value: str | None, now: datetime) -> float | None:
    """The seconds that a ``Retry-After`` asks for, as a number or an HTTP date; None when it says neither."""
    text = (value or "").strip()
    if re.fullmatch(r"[0-9]+", text):
        return float(text)
    try:
        date = parsedate_to_datetime(text)
        if date.tzinfo is None:
            date = date.replace(tzinfo=UTC)
        return max(0.0, (date - now).total_seconds())
    except (ValueError, TypeError, OverflowError):
        return None


def _unresolved(exc: Exception) -> bool:
    """Whether the name of the host could not be resolved."""
    cause = exc.args[0] if isinstance(exc, requests.ConnectionError) and exc.args else None
    return isinstance(getattr(cause, "reason", None), NameResolutionError)
