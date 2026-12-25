"""The HTTP client of the providers (private, design 7.1). A failed request is a reason, never an exception.

What it says about a request, in ``Fetched.detail`` and in the log, is the host, the path and what happened: never the
parameters, and never the message of an exception. Only for an exception that is no fault of the network, which is a
mistake of a program, a DEBUG line holds the traceback, through ``clean``.

Every limit is a key of the table ``[http]`` of the configuration (``HttpLimits``); none has a default here.

A try takes ``request_max_s``, from the first request to the end of the body, with its redirects and all its waits, and
a body has ``max_body_mb`` MiB at most. The time is that of ``timer``, which counts seconds that pass and which nobody
can set, not that of the clock. The TLS socket keeps the limit in every phase of the answer (``_limit``). An answer that
ends early, as its time is over or its connection fails, keeps its status once the first line was read.

``connect_timeout_s`` is also the time-out of the TLS handshake and of each write. A try may pass its limit by one
connect (that time for each address of the host), one handshake (that time in all) or one sending (that time for each
write), and by the name look-up, which takes as long as the system does; it ends right after. Bounded only for each
read are the answer of a proxy to CONNECT (``connect_timeout_s``) and, through a proxy that itself speaks TLS, the
handshake (``connect_timeout_s``) and the answer (``read_timeout_s``) of the host; the time is then looked at between
two reads of the body, as with a session that has its own adapter for https.

A certificate that is taken out of the bundle on the disk stays trusted until the process ends.
"""

from __future__ import annotations

import hashlib
import json
import logging
import math
import re
import threading
import time
import traceback
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from email.utils import parsedate_to_datetime
from http.cookiejar import DefaultCookiePolicy
from typing import Any, cast
from urllib.parse import urljoin

import requests
from requests.adapters import HTTPAdapter
from urllib3.exceptions import HTTPError, NameResolutionError
from urllib3.util import parse_url

from crypto_quant import __version__
from crypto_quant._redact import clean
from crypto_quant.config.schema import SCHEMA
from crypto_quant.models import Clock, Download, GapReason
from crypto_quant.providers._limit import Adapter, SlowError, Try, current
from crypto_quant.providers.base import HttpLimits

_log = logging.getLogger(__name__)

_REDIRECTS = 3
_MOVED = (301, 302, 303, 307, 308)
_GEO = (403, 451)
_RATE = (418, 429)
_PIECE = 64 * 1024  # bytes read at once
_NETWORK = (OSError, HTTPError)  # what requests and urllib3 raise; the errors of requests are OSErrors
_MAX_HOLD = SCHEMA.tables["http"]["max_hold_s"].maximum  # limits made by hand have not been checked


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

    A wait that a venue asks for with a 429 or 418, or in the ``Retry-After`` of a 503, holds for all calls of all
    threads as soon as the headers are there. Until it has passed, a call gives a "rate_limit" gap without a request,
    unless a call is about to try again and the wait is at most ``max_wait_s``: then the others wait with it. A wait
    longer than ``max_hold_s`` is held for that time only.
    """

    def __init__(
        self,
        clock: Clock,
        limits: HttpLimits,
        *,
        venue_per_second: float | None = None,
        session: requests.Session | None = None,
        sleep: Callable[[float], None] = time.sleep,
        terms_version: str = "",
        timer: Callable[[], float] = time.monotonic,
    ) -> None:
        """Hold one pace over all calls: that of ``limits``, or of the venue when that is slower.

        Args:
            clock: Where the time comes from.
            limits: The table ``[http]`` of the configuration.
            venue_per_second: Requests in a second that the venue allows; None when that is not known to be less.
            session: Sends the requests; it stops keeping cookies, and the adapter of ``requests`` for https is replaced
                by one whose connections can be cut. Its hooks must neither raise nor read the body. It must not have
                retries in an adapter, which would be neither paced nor counted.
            sleep: Waits.
            terms_version: Of the terms under which the data is fetched.
            timer: Seconds that pass, from any start.

        Raises:
            ValueError: A pace is not above zero, or ``max_hold_s`` is not finite or above the bound of the schema.
        """
        paces = [limits.requests_per_second, *([] if venue_per_second is None else [venue_per_second])]
        if not all(pace > 0 for pace in paces):
            raise ValueError(f"requests_per_second and venue_per_second must be above zero: {paces}")
        if not (math.isfinite(limits.max_hold_s) and limits.max_hold_s <= cast("float", _MAX_HOLD)):
            raise ValueError(f"max_hold_s must be finite and at most {_MAX_HOLD}: {limits.max_hold_s}")
        self.clock = clock
        self.limits = limits
        self.session = requests.Session() if session is None else session
        self.session.cookies.set_policy(DefaultCookiePolicy(allowed_domains=()))
        if type(self.session.get_adapter("https://")) is HTTPAdapter:  # another one is the caller's choice
            self.session.mount("https://", Adapter())
        self._interval = 1 / min(paces)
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
            fetched, again, waits = self._try(url, params, faults, limited)
            if fetched.reason is None:
                return fetched
            wait = 0.0  # what the venue asked for is waited for before the next request, as every call does
            if waits is None:
                waits = again and faults < self.limits.retries
                wait = min(self.limits.backoff_s * 2**faults, self.limits.max_wait_s) if waits else 0.0
            if not waits:
                _log.warning("request failed: %s", fetched.detail)
                return fetched
            if fetched.status in _RATE:
                limited += 1
            else:
                faults += 1
            _log.info("trying again in %.3g s: %s", wait or self._left()[0], fetched.detail)
            if wait > 0:
                self._sleep(wait)

    def _try(
        self, url: str, params: Mapping[str, str | int] | None, faults: int, limited: int
    ) -> tuple[Fetched, bool, bool | None]:
        """One try after so many faults and answers of 429 or 418.

        Returns:
            What it gave, whether it may be tried again as a fault, and what ``_ask`` says of its answer.
        """
        now, waits = Try(self._timer, self.limits.request_max_s), None
        outer = current.set(now)  # until the body is read
        try:
            with self._get(url, params, now) as response:  # closes it, whatever happens
                waits = self._ask(response, now, faults, limited)
                return (*self._read(response, now), waits)
        except _HeldError as held:
            until = self.clock.now() + timedelta(seconds=held.seconds)
            detail = f"rate limited until {until.isoformat(timespec='seconds')}"
            return self._gap("rate_limit", url, detail), False, None
        except Exception as exc:  # whatever requests and urllib3 raise
            return (*self._fault(url, now.fault or exc), waits)
        finally:
            current.reset(outer)

    def _get(self, url: str, params: Mapping[str, str | int] | None, now: Try) -> requests.Response:
        """Send, and follow the redirects that stay on the host; another one is the answer, its body not yet read."""
        hooks = self.session.hooks.get("response") or []  # as requests reads them: one function, or some
        redirects = 0
        while True:
            self._turn(now)
            now.start()
            moved: list[str] = []

            def set_aside(response: requests.Response, moved: list[str] = moved, **_: object) -> None:
                # With a Location, requests reads the whole body of a redirect before it gives the answer.
                moved.append(response.headers.pop("Location", ""))

            now.in_headers = True
            response = self.session.get(
                url,
                params=params,
                headers={"User-Agent": f"crypto-quant/{__version__}"},
                auth=_no_auth,
                timeout=(self.limits.connect_timeout_s, self.limits.read_timeout_s),
                allow_redirects=False,  # so another host gets no request at all
                stream=True,  # the status is known before the body is read
                hooks={"response": [*([hooks] if callable(hooks) else hooks), set_aside]},
            )
            now.in_headers = False
            location = moved[-1] if moved else ""
            # A fault here came with the headers: they are not followed. A server that just closes the connection in the
            # headers leaves no fault, so a Location can still be cut short; it stays on the host.
            if response.status_code not in _MOVED or not location or redirects == _REDIRECTS or now.fault:
                return response
            try:
                target = urljoin(response.url, location)
                if not _same_host(response.url, target):
                    return response
            except ValueError:  # an address that cannot be read is not followed
                return response
            response.close()
            url, params, redirects = target, None, redirects + 1

    def _ask(self, response: requests.Response, now: Try, faults: int, limited: int) -> bool | None:
        """Hold all calls for the wait that an answer asks for; whether this one tries again after it.

        Returns:
            None when the answer asks for no wait.
        """
        status, asked = response.status_code, None
        if not now.fault:  # else it may be cut short; it may be too when the server just closed, which is no fault
            asked = _retry_after(response.headers.get("Retry-After"), self.clock.now())
        if status in _RATE:
            asked = self.limits.rate_limit_wait_s if asked is None else asked
            more = limited + 1 < self.limits.rate_limit_tries
        elif status == 503 and asked is not None:
            more = faults < self.limits.retries
        else:
            return None
        waits = more and asked <= self.limits.max_wait_s
        self._hold(asked, closed=not waits)
        return waits

    def _turn(self, now: Try) -> None:
        """Wait until a request may be sent: for the pace, and for a wait that the venue asked for.

        Raises:
            _HeldError: The venue is not to be asked yet, and no call is about to.
            SlowError: The time of the try is over, or would be before the wait is.
        """
        while True:
            left, closed = self._left()
            if left:
                if closed:
                    raise _HeldError(left)
                self._pause(left, now)
                continue
            if not self._lock.acquire(timeout=max(0.0, min(now.left(), threading.TIMEOUT_MAX))):
                raise SlowError
            try:
                if self._sent is not None:
                    since = (self.clock.now() - self._sent).total_seconds()
                    wait = min(self._interval - since, self._interval)  # the clock may have jumped back
                    if wait > 0:
                        self._pause(wait, now)
                if not self._left()[0]:  # a 429 may have come while this one waited
                    if now.left() <= 0:
                        raise SlowError
                    self._sent = self.clock.now()
                    return
            finally:
                self._lock.release()

    def _pause(self, seconds: float, now: Try) -> None:
        """Sleep, unless the time of the try is over before."""
        if seconds >= now.left():
            raise SlowError
        self._sleep(seconds)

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
        seconds = min(seconds, self.limits.max_hold_s)  # here only: whether to wait is decided on what was asked
        with self._state:
            left = self._remaining()
            self._closed = closed or (left > 0 and self._closed)
            if seconds >= left:  # a shorter wait does not end a longer one
                self._wait = (self.clock.now(), self._timer(), seconds)

    def _read(self, response: requests.Response, now: Try) -> tuple[Fetched, bool]:
        """What an answer gives, and whether it may be tried again as a fault."""
        status, url = response.status_code, response.url
        body = bytearray()
        fault: Exception | None = now.fault
        # Of other answers nothing is used. After a fault nothing is read: closed unread, the connection is not kept.
        if not fault and (status == 200 or 400 <= status < 500):
            try:
                self._fill(body, response, now)
            except Exception as exc:
                # Chunks can be all there before the fault. But a size that is cut can look like the last one, so only
                # what would not be JSON if it were cut counts as whole.
                whole = now.fault and response.raw.chunked and isinstance(_json(body), dict | list)
                fault = None if whole else now.fault or exc
        if fault and status == 200:
            return self._fault(url, fault, status=status)
        received_at = self.clock.now()
        if status != 200:
            happened = f"status {status}"
            if isinstance(fault, SlowError):
                happened += ", the answer took too long"
            elif fault:
                self._trace(fault)  # it costs only the error of the venue
            error_body = _json(body) if 400 <= status < 500 and not fault else None
            gap = self._gap(
                _reason(status), url, happened, status=status, error_body=error_body, received_at=received_at
            )
            return gap, status >= 500 or (fault is not None and status < 400)
        download = None
        if body:
            sha256 = hashlib.sha256(body).hexdigest()
            download = Download(_address(url), received_at, len(body), sha256, self._terms_version, 0)
        payload = _json(body)
        if payload is None:
            happened = "status 200 without JSON"
            gap = self._gap("error", url, happened, status=status, download=download, received_at=received_at)
            return gap, True
        return Fetched(payload, None, "", received_at, download, status, None, False), False

    def _fill(self, body: bytearray, response: requests.Response, now: Try) -> None:
        """Read the body in pieces, its transport encoding undone, within the limits of time and size."""
        while True:
            if not now.kept and now.left() <= 0:  # no socket of ours: the time is looked at here
                raise SlowError
            piece = response.raw.read1(_PIECE, decode_content=True)  # gives what one read of the socket brings
            if not piece:
                return
            body += piece
            if len(body) > self.limits.max_body_mb * 1024 * 1024:
                raise _LargeError

    def _fault(self, url: str, exc: Exception, *, status: int | None = None) -> tuple[Fetched, bool]:
        """The gap of an exception, and whether to try again."""
        happened, again = type(exc).__name__, isinstance(exc, _NETWORK)
        if isinstance(exc, _LargeError):
            happened = "the body is too large"
        elif isinstance(exc, SlowError):
            happened = "the answer took too long"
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
        return json.loads(body, parse_constant=_not_json, parse_int=_integer)
    except (ValueError, RecursionError):
        return None


def _integer(digits: str) -> int | float:
    """An integer of JSON; infinity for one that is too long for Python, so that it spoils its own place only."""
    try:
        return int(digits)
    except ValueError:  # more than 4300 digits
        return -math.inf if digits.startswith("-") else math.inf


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
