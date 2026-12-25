"""Cut the connections of a try that has taken too long, whatever it is doing with them (private).

A check between two reads cannot bound a try: ``urllib3`` and ``http.client`` go on reading inside one call for as long
as bytes arrive, in response headers and in the header of a gzip body. So a thread watches the timer and shuts down the
sockets of the try, which ends the call that reads them.

A connection gives its socket to the ``Watch`` of its thread when it connects and at each request, and it is taken back
when it returns to its pool, where another request may get it. A connection that was cut counts as dropped. The
status of an answer is kept as soon as its first line is read, as a cut in the headers can end in an exception.

Shutting down does not end everything. On Windows a read that waits for a silent peer goes on, so the caller cuts one
read timeout before its limit. The name look-up and the TCP connect give no socket to shut down.
"""

from __future__ import annotations

import socket
import threading
from collections.abc import Callable
from contextlib import suppress
from http.client import HTTPResponse
from typing import Any, Self

from requests.adapters import HTTPAdapter
from urllib3.connection import HTTPSConnection
from urllib3.connectionpool import HTTPSConnectionPool

__all__: list[str] = []

_POLL = 0.05  # seconds between two looks at the timer
_SOCKETS = threading.Lock()  # of who holds which connection


class Watch:
    """The sockets of one try; a context in which the connections of this thread give them to it."""

    def __init__(self, timer: Callable[[], float], limit: float) -> None:
        """Watch from ``started``, which the caller sets, for ``limit`` seconds of ``timer``."""
        self.started: float | None = None
        self.cut = False  # whether the sockets were shut down
        self.status: int | None = None  # of the last answer whose first line was read
        self._timer = timer
        self._limit = limit
        self._held: list[tuple[_Connection, socket.socket]] = []
        self._over = threading.Event()
        self._thread: threading.Thread | None = None

    @property
    def holds(self) -> bool:
        """Whether there is a socket to shut down; a session with its own adapter gives none."""
        return bool(self._held)

    def late(self) -> bool:
        """Whether the time of the try is over."""
        return self.started is not None and self._timer() - self.started > self._limit

    def add(self, connection: _Connection, sock: Any) -> None:
        """Take the socket of a connection; a duplicate, which stays usable when TLS takes the socket over."""
        try:
            handle = socket.fromfd(sock.fileno(), socket.AF_INET, socket.SOCK_STREAM)
        except (AttributeError, OSError, ValueError):  # nothing that could be shut down
            return
        with _SOCKETS:
            connection.watch = self
            self._held.append((connection, handle))
            if self.cut:
                _shut(connection, handle)
        if self._thread is None:
            self._thread = threading.Thread(target=self._run, name="crypto-quant-watch", daemon=True)
            self._thread.start()

    def _run(self) -> None:
        while not self._over.wait(_POLL):
            if self.late():
                self._cut()
                return

    def _cut(self) -> None:
        with _SOCKETS:
            if self._over.is_set():
                return
            self.cut = True
            for connection, handle in self._held:
                if connection.watch is self:  # else it is back in its pool, or another's
                    _shut(connection, handle)

    def __enter__(self) -> Self:
        """Start to take the sockets of this thread."""
        _current.watch = self
        return self

    def __exit__(self, *_: object) -> None:
        """Take no more."""
        _current.watch = None

    def close(self) -> None:
        """End the thread and let the sockets go; after this nothing is cut."""
        with _SOCKETS:
            self._over.set()
        if self._thread:
            self._thread.join()
        with _SOCKETS:
            for connection, handle in self._held:
                if connection.watch is self:
                    connection.watch = None
                handle.close()


class _Current(threading.local):
    watch: Watch | None = None


_current = _Current()


def _shut(connection: _Connection, handle: socket.socket) -> None:
    connection.was_cut = True
    with suppress(OSError):  # the peer may have closed it
        handle.shutdown(socket.SHUT_RDWR)


class _Response(HTTPResponse):
    def begin(self) -> None:
        try:
            super().begin()
        finally:  # the request to a proxy does not come this way
            if _current.watch and isinstance(self.status, int):
                _current.watch.status = self.status


class _Connection(HTTPSConnection):
    response_class = _Response
    watch: Watch | None = None
    was_cut = False

    def _new_conn(self) -> socket.socket:
        sock = super()._new_conn()  # before the TLS handshake and the request to a proxy
        self.was_cut = False
        if _current.watch:
            _current.watch.add(self, sock)
        return sock

    def request(self, *args: Any, **kwargs: Any) -> None:
        if _current.watch and self.sock is not None:  # also a connection that is used again
            _current.watch.add(self, self.sock)
        super().request(*args, **kwargs)

    @property
    def is_connected(self) -> bool:
        return not self.was_cut and super().is_connected


class _Pool(HTTPSConnectionPool):
    ConnectionCls = _Connection  # pyrefly: ignore[bad-assignment]

    def _put_conn(self, conn: Any) -> None:
        if isinstance(conn, _Connection):
            with _SOCKETS:
                conn.watch = None
        super()._put_conn(conn)


def _watch_pools(manager: Any) -> None:
    manager.pool_classes_by_scheme = {**manager.pool_classes_by_scheme, "https": _Pool}


class Adapter(HTTPAdapter):
    """The adapter of ``requests``, with connections that a ``Watch`` can cut, also through a proxy."""

    def init_poolmanager(self, *args: Any, **kwargs: Any) -> None:
        """Make the pools as usual, of connections that can be cut."""
        super().init_poolmanager(*args, **kwargs)
        _watch_pools(self.poolmanager)

    def proxy_manager_for(self, proxy: str, **proxy_kwargs: Any) -> Any:
        """Do the same for the pools of a proxy; those of SOCKS have their own connections."""
        manager = super().proxy_manager_for(proxy, **proxy_kwargs)
        if not proxy.lower().startswith("socks"):
            _watch_pools(manager)
        return manager
