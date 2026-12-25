"""End a try that takes too long, at the TLS socket that it waits for (private).

``http.client`` and ``urllib3`` read an answer, its status line, headers and body, with ``recv_into`` of the socket, and
go on for as long as bytes arrive. So the socket itself knows the ``Try`` of its thread, and waits no longer than the
time that is left. When that is over, or the connection breaks, it says that the answer ends there: the status that was
read is not lost, and ``Try.fault`` says that the end is not the true one. Its connection is shut down, so that the pool
drops it.
"""

from __future__ import annotations

import logging
import math
import pathlib
import socket
import ssl
from collections.abc import Callable
from contextlib import suppress
from contextvars import ContextVar
from typing import Any

from requests.adapters import DEFAULT_CA_BUNDLE_PATH, HTTPAdapter
from requests.utils import prepend_scheme_if_needed, select_proxy
from urllib3.util import create_urllib3_context

__all__: list[str] = []


class SlowError(TimeoutError):
    """The time of a try is over."""


class Try:
    """The time of one try, and what broke its answer off."""

    def __init__(self, timer: Callable[[], float], limit: float) -> None:
        """Count ``limit`` seconds of ``timer`` from ``start`` on."""
        self.fault: Exception | None = None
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
    def do_handshake(self, block: bool = False) -> None:
        self._limited(super().do_handshake, block)

    def send(self, data: Any, flags: int = 0) -> int:
        return self._limited(super().send, data, flags)

    def recv(self, buflen: int = 1024, flags: int = 0) -> bytes:  # of a proxy that speaks TLS
        return self._read(b"", super().recv, buflen, flags)

    def recv_into(self, buffer: Any, nbytes: int | None = None, flags: int = 0) -> int:
        return self._read(0, super().recv_into, buffer, nbytes, flags)

    def _read(self, end: Any, call: Callable[..., Any], *args: Any) -> Any:
        """Read; ``end``, which says that the peer has closed, when the time is over or the connection breaks."""
        now = current.get()
        if now is None:
            return call(*args)
        if now.fault is None:
            try:
                return self._limited(call, *args)
            except OSError as exc:
                now.fault = exc
                with suppress(OSError):  # the peer may have closed it
                    self.shutdown(socket.SHUT_RDWR)
        return end  # also from now on: after the shutdown a read would no longer be one of TLS

    def _limited(self, call: Callable[..., Any], *args: Any) -> Any:
        """Call with the timeout of the socket, or the time that is left if that is less."""
        now, usual = current.get(), self.gettimeout()
        if now is None:
            return call(*args)
        left = now.left()
        if left >= (math.inf if usual is None else usual):
            return call(*args)
        if left > 0:  # a timeout of 0 would mean not to wait at all
            self.settimeout(left)
            try:
                return call(*args)
            except TimeoutError:
                pass
            finally:
                self.settimeout(usual)
        now.fault = SlowError()
        raise now.fault


class Adapter(HTTPAdapter):
    """The adapter of ``requests``, whose connections end with the ``Try`` of their thread, also through a proxy."""

    def init_poolmanager(self, *args: Any, **kwargs: Any) -> None:
        """Make the pools as usual."""
        self._contexts: dict[Any, ssl.SSLContext] = {}  # by what is trusted; one for each, or no connection is kept
        super().init_poolmanager(*args, **kwargs)

    def build_connection_pool_key_attributes(self, request: Any, verify: Any, cert: Any = None) -> Any:
        """Give the pool, of a proxy too, the context that makes our sockets."""
        host, pool = super().build_connection_pool_key_attributes(request, verify, cert)
        return host, {**pool, "ssl_context": self._context(verify)}

    def get_connection_with_tls_context(self, request: Any, verify: Any, proxies: Any = None, cert: Any = None) -> Any:
        """Do the same for the connection to a proxy that itself speaks TLS."""
        proxy = select_proxy(request.url, proxies)
        if proxy and proxy.lower().startswith("https:"):  # the manager of a proxy is made once
            self.proxy_manager_for(prepend_scheme_if_needed(proxy, "http"), proxy_ssl_context=self._context(verify))
        return super().get_connection_with_tls_context(request, verify, proxies, cert)

    def _context(self, verify: Any) -> ssl.SSLContext:
        if verify not in self._contexts:
            context = create_urllib3_context(cert_reqs=ssl.CERT_REQUIRED if verify else ssl.CERT_NONE)
            context.sslsocket_class = _Socket
            if verify:
                bundle = DEFAULT_CA_BUNDLE_PATH if verify is True else verify
                context.load_verify_locations(**{"capath" if pathlib.Path(bundle).is_dir() else "cafile": bundle})
            self._contexts.setdefault(verify, context)  # another thread may have been first
        return self._contexts[verify]
