"""The HTTP client of the providers (private, design 7.1). A failed request is a reason, never an exception.

What it says about a request, in ``Fetched.detail`` and in the log, is the host, the path and what happened: never the
parameters, and never the message of an exception.
"""

from __future__ import annotations

import hashlib
import json
import logging
import re
import threading
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from http.cookiejar import DefaultCookiePolicy
from typing import Any
from urllib.parse import urljoin

import requests
from urllib3.exceptions import NameResolutionError
from urllib3.util import parse_url

from crypto_quant import __version__
from crypto_quant._redact import clean
from crypto_quant.models import Clock, Download, GapReason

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
    unknown_host: bool


class Http:
    """GET requests for JSON, at a limited pace and with further tries. Threads may share one."""

    def __init__(
        self,
        clock: Clock,
        *,
        per_second: float = 5.0,
        session: requests.Session | None = None,
        sleep: Callable[[float], None] = time.sleep,
        terms_version: str = "",
    ) -> None:
        """Hold the pace of ``per_second`` requests over all calls.

        Args:
            clock: Where the time comes from.
            per_second: Requests in a second at most.
            session: Sends the requests; it stops keeping cookies.
            sleep: Waits.
            terms_version: Of the terms under which the data is fetched.

        Raises:
            ValueError: ``per_second`` is not above zero.
        """
        if not per_second > 0:
            raise ValueError(f"per_second must be above zero: {per_second}")
        self.clock = clock
        self.session = requests.Session() if session is None else session
        self.session.cookies.set_policy(DefaultCookiePolicy(allowed_domains=()))
        self._interval = 1 / per_second
        self._sleep = sleep
        self._terms_version = terms_version
        self._lock = threading.Lock()
        self._sent: datetime | None = None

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
            headers: Mapping[str, str] = {}
            try:
                response = self._get(url, params)
                headers = response.headers
                fetched = self._read(response)
            except Exception as exc:  # whatever requests and urllib3 raise, also while the body is read
                fetched = self._gap("error", url, type(exc).__name__, unknown_host=_unresolved(exc))
            if fetched.reason is None:
                return fetched
            wait = None
            if fetched.status in _RATE:
                limited += 1
                asked = _retry_after(headers.get("Retry-After"), self.clock.now())
                if limited < _LIMITED and asked <= _LONGEST:
                    wait = asked
            elif (fetched.status is None or fetched.status == 200 or fetched.status >= 500) and faults < len(_BACKOFF):
                wait = _BACKOFF[faults]
                faults += 1
            if wait is None:
                _log.warning("request failed: %s", fetched.detail)
                return fetched
            _log.info("trying again in %g s: %s", wait, fetched.detail)
            if wait > 0:
                self._sleep(wait)

    def _get(self, url: str, params: Mapping[str, str | int] | None) -> requests.Response:
        """Send, and follow the redirects that stay on the host; another one is the answer."""
        redirects = 0
        while True:
            self._pace()
            response = self.session.get(
                url,
                params=params,
                headers={"User-Agent": f"crypto-quant/{__version__}"},
                auth=_no_auth,
                timeout=_TIMEOUT,
                allow_redirects=False,  # so another host gets no request at all
            )
            location = response.headers.get("Location")
            if response.status_code not in _MOVED or not location or redirects == _REDIRECTS:
                return response
            target = urljoin(response.url, location)
            if not _same_host(response.url, target):
                return response
            url, params, redirects = target, None, redirects + 1

    def _pace(self) -> None:
        with self._lock:
            if self._sent is not None:
                since = (self.clock.now() - self._sent).total_seconds()
                wait = min(self._interval - since, self._interval)  # the clock may have jumped back
                if wait > 0:
                    self._sleep(wait)
            self._sent = self.clock.now()

    def _read(self, response: requests.Response) -> Fetched:
        received_at = self.clock.now()
        status, body = response.status_code, response.content
        address = _address(response.url)
        if status != 200:
            reason: GapReason = "geo" if status in _GEO else "rate_limit" if status in _RATE else "error"
            error_body = _json(body) if 400 <= status < 500 else None
            happened = f"status {status}"
            return self._gap(
                reason, response.url, happened, status=status, error_body=error_body, received_at=received_at
            )
        download = None
        if body:
            sha256 = hashlib.sha256(body).hexdigest()
            download = Download(address, received_at, len(body), sha256, self._terms_version, 0)
        payload = _json(body)
        if payload is None:
            happened = "status 200 without JSON"
            return self._gap("error", response.url, happened, status=status, download=download, received_at=received_at)
        return Fetched(payload, None, "", received_at, download, status, None, False)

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
        received_at: datetime | None = None,  # None: now, for a fault that left no answer
    ) -> Fetched:
        detail = clean(f"{_address(url).removeprefix('https://')}: {happened}")
        return Fetched(
            None, reason, detail, received_at or self.clock.now(), download, status, error_body, unknown_host
        )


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


def _json(body: bytes) -> Any | None:
    """The value of a body; None when it is no JSON."""
    try:
        return json.loads(body, parse_constant=_not_json)
    except (ValueError, RecursionError):
        return None


def _not_json(constant: str) -> None:
    raise ValueError(f"{constant} is not JSON")


def _retry_after(value: str | None, now: datetime) -> float:
    """The seconds that a ``Retry-After`` asks for, as a number or an HTTP date."""
    text = (value or "").strip()
    if re.fullmatch(r"[0-9]+", text):
        return float(text)
    try:
        date = parsedate_to_datetime(text)
        if date.tzinfo is None:
            date = date.replace(tzinfo=UTC)
        return max(0.0, (date - now).total_seconds())
    except (ValueError, TypeError, OverflowError):
        return _WAIT


def _unresolved(exc: Exception) -> bool:
    """Whether the name of the host could not be resolved."""
    cause = exc.args[0] if isinstance(exc, requests.ConnectionError) and exc.args else None
    return isinstance(getattr(cause, "reason", None), NameResolutionError)
