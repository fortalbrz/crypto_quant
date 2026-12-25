"""End a try that takes too long, at the TLS socket that it waits for (private).

``http.client`` and ``urllib3`` read an answer, its status line, headers and body, with ``recv_into`` of the socket, and
go on for as long as bytes arrive. So the socket itself knows the ``Try`` of its thread, and waits no longer than the
time that is left. When that is over, or a read fails, ``Try.fault`` says so. In the headers the answer then just ends,
or its status, which was read, would be lost; in the body the fault is raised, so that ``urllib3`` closes the
connection. A server that closes the connection too early, without an error, leaves no fault.

The connect, the TLS handshake and the sending keep the time-outs of ``requests``. Through a proxy that itself speaks
TLS no socket of ours is used, and each read has its own time-out.
"""

from __future__ import annotations

import logging
import math
import ssl
from collections.abc import Callable
from contextvars import ContextVar
from typing import Any

from requests.adapters import HTTPAdapter
from urllib3.util import create_urllib3_context

__all__: list[str] = []


class SlowError(TimeoutError):
    """The time of a try is over."""


class Try:
    """The time of one try, and what broke its answer off."""

    def __init__(self, timer: Callable[[], float], limit: float) -> None:
        """Count ``limit`` seconds of ``timer`` from ``start`` on."""
        self.fault: Exception | None = None
        self.in_headers = False  # whether an answer is awaited whose status would be lost
        self.kept = False  # whether a socket keeps the time; another adapter or a proxy may bring its own
        self._timer = timer
        self._limit = limit
        self._end = math.inf

    def start(self) -> None:
        """Start to count, unless it is counted already."""
        if self._end == math.inf:
            self._end = self._timer() + self._limit

    def left(self) -> float:
        """The seconds that are left; without end before the start."""
        return self._end - self._timer()


current: ContextVar[Try | None] = ContextVar("current", default=None)  # the try of this thread

# It warns of headers that broke off with the whole address, whose parameters may hold a key. In a try, ``Try.fault``
# tells of them; everybody else keeps the warning.
logging.getLogger("urllib3.connection").addFilter(lambda _: current.get() is None)


class _Socket(ssl.SSLSocket):
    def recv_into(self, buffer: Any, nbytes: int | None = None, flags: int = 0) -> int:
        """Read, for as long as the try has time; 0, the end, when that fails in the headers."""
        now = current.get()
        if now is None:
            return super().recv_into(buffer, nbytes, flags)
        now.kept = True
        if now.fault is None:
            usual, left = self.gettimeout(), now.left()
            shorter = left < (math.inf if usual is None else usual)
            try:
                if left > 0:  # a timeout of 0 would mean not to wait at all
                    if shorter:
                        self.settimeout(left)
                    return super().recv_into(buffer, nbytes, flags)
                now.fault = SlowError()
            except OSError as exc:
                now.fault = SlowError() if shorter and isinstance(exc, TimeoutError) else exc
            finally:
                self.settimeout(usual)
        if now.in_headers:
            return 0
        raise now.fault


class Adapter(HTTPAdapter):
    """The adapter of ``requests``, with sockets that keep the time of the ``Try`` of their thread."""

    def init_poolmanager(self, *args: Any, **kwargs: Any) -> None:
        """Make the pools as usual."""
        self._contexts: dict[Any, ssl.SSLContext] = {}
        super().init_poolmanager(*args, **kwargs)

    def build_connection_pool_key_attributes(self, request: Any, verify: Any, cert: Any = None) -> Any:
        """Give the pool a context that makes our sockets, also behind a proxy.

        ``urllib3`` loads what is trusted and the certificate of the client into it at each connection, and nothing
        takes them out again. So each pair of them has its own; a new one each time would keep no connection.
        """
        host, pool = super().build_connection_pool_key_attributes(request, verify, cert)
        context = self._contexts.get((verify, cert))
        if context is None:
            context = create_urllib3_context(cert_reqs=ssl.CERT_REQUIRED if verify else ssl.CERT_NONE)
            context.sslsocket_class = _Socket
            context = self._contexts.setdefault((verify, cert), context)  # another thread may have been first
        return host, {**pool, "ssl_context": context}
