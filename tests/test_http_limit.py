"""The time limit of a try, over TLS against a real socket on 127.0.0.1. A try takes at most 0.4 s here, not 300 s.

The certificate is made during the test. A server stops by itself after two seconds, so a test ends then even when
nothing cuts the connection.
"""

from __future__ import annotations

import gzip
import socket
import ssl
import struct
import sys
import threading
import time
from collections.abc import Callable, Iterator
from datetime import UTC, datetime
from functools import partial
from pathlib import Path
from types import SimpleNamespace
from typing import Any, NamedTuple

import pytest
import requests
import trustme
import urllib3.connection
from urllib3.util.ssltransport import SSLTransport

from crypto_quant.providers import _http
from crypto_quant.providers._http import Fetched, Http
from crypto_quant.providers._limit import Adapter, SlowError, Try, current

LIMIT = 0.4  # seconds that a try may take
SOON = 1.2  # seconds within which a call must end that the limit ends
LIFE = 2.0  # seconds after which a server stops
OK = b'{"items": [1, 2]}'
OK_JSON = {"items": [1, 2]}
GZIP_WITHOUT_END = b"\x1f\x8b\x08\x08" + bytes(6)  # a header whose file name has not ended
CONNECTED = b"HTTP/1.1 200 OK\r\n\r\n"  # what a proxy says
RESET = struct.pack("hh" if sys.platform == "win32" else "ii", 1, 0)  # closes with a reset, for SO_LINGER


class Reply(NamedTuple):
    data: bytes
    drip: bool = False  # then a byte every 0.02 s until the server stops
    delay: float = 0.0
    close: bool = False  # after the data
    reset: bool = False  # the connection, after the data and time to read it
    raw: bool = False  # not packed in TLS


def message(status: int, body: bytes, *headers: str, length: int | None = None) -> bytes:
    lines = [f"HTTP/1.1 {status} x", *([] if length == -1 else [f"Content-Length: {length or len(body)}"]), *headers]
    return "\r\n".join([*lines, "", ""]).encode() + body


class Server:
    """Answers each request that comes with the next reply; the last one repeats.

    ``first`` is the answer to what comes before TLS: the request to a proxy, or the start of the handshake. Without
    replies nothing is read after the handshake. ``outer`` is a proxy that speaks TLS itself: all is packed once more.
    """

    def __init__(self, tls: ssl.SSLContext, *replies: Reply, first: Reply | None = None, outer: bool = False) -> None:
        self.tls, self.replies, self.first, self.outer = tls, list(replies), first, outer
        self.connections, self.stopped = 0, threading.Event()
        self.requests: list[str] = []  # their paths
        self.listener = socket.create_server(("127.0.0.1", 0))
        self.listener.settimeout(0.05)
        self.url = f"https://127.0.0.1:{self.listener.getsockname()[1]}/v1"
        self.end = time.monotonic() + LIFE
        self.threads = [threading.Thread(target=self.accept)]
        self.threads[0].start()

    def alive(self) -> bool:
        return not self.stopped.is_set() and time.monotonic() < self.end

    def accept(self) -> None:
        while self.alive():
            try:
                connection, _ = self.listener.accept()
            except TimeoutError:
                continue
            self.connections += 1
            self.threads.append(threading.Thread(target=self.serve, args=(connection,)))
            self.threads[-1].start()

    def secure(self, connection: Any) -> Any:
        """The connection after what comes before the requests."""
        connection.settimeout(LIFE)
        if self.outer:
            connection = self.tls.wrap_socket(connection, server_side=True)
        if self.first:
            connection.recv(4096)
            if not self.answer(connection, self.first):
                raise ConnectionError  # it has ended
        if self.outer:
            inner: Any = SimpleNamespace(wrap_bio=partial(self.tls.wrap_bio, server_side=True))
            return SSLTransport(connection, inner)
        return self.tls.wrap_socket(connection, server_side=True)

    def serve(self, connection: Any) -> None:
        try:
            connection = self.secure(connection)
            connection.settimeout(0.05)
            while not self.replies and self.alive():
                self.stopped.wait(0.02)
            received = b""
            while self.alive():
                if b"\r\n\r\n" in received:
                    self.requests.append(received.split()[1].decode())
                    received = received.partition(b"\r\n\r\n")[2]
                    if not self.answer(connection, self.replies.pop(0) if len(self.replies) > 1 else self.replies[0]):
                        return
                    continue
                try:
                    data = connection.recv(4096)
                except TimeoutError:
                    continue
                if not data:
                    return
                received += data
        except OSError:  # the client has gone
            pass
        finally:
            connection.close()

    def answer(self, connection: socket.socket, reply: Reply) -> bool:
        """Send a reply; whether the connection goes on."""

        def send(data: bytes) -> None:
            if reply.raw:
                socket.socket.send(connection, data)
            else:
                connection.sendall(data)

        self.stopped.wait(reply.delay)
        send(reply.data)
        while reply.drip and not self.stopped.wait(0.02) and self.alive():
            send(b"a")
        if reply.reset:
            self.stopped.wait(0.1)
            connection.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, RESET)
        return not (reply.drip or reply.close or reply.reset)

    def close(self) -> None:
        self.stopped.set()
        for thread in self.threads:  # the first one accepts and may add others
            thread.join()
        self.listener.close()


class Authority(NamedTuple):
    tls: ssl.SSLContext  # of the servers
    bundle: Path  # what a client has to trust


@pytest.fixture(scope="module")
def authority(tmp_path_factory) -> Authority:
    made, tls = trustme.CA(), ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    made.issue_cert("127.0.0.1", "api.example.invalid").configure_cert(tls)
    bundle = tmp_path_factory.mktemp("authority") / "ca.pem"
    made.cert_pem.write_to_path(str(bundle))
    return Authority(tls, bundle)


@pytest.fixture
def serve(local_ports, authority) -> Iterator[Callable[..., Server]]:
    servers: list[Server] = []

    def start(*replies: Reply, **options: Any) -> Server:
        servers.append(Server(authority.tls, *replies, **options))
        local_ports.add(servers[-1].listener.getsockname()[1])
        return servers[-1]

    yield start
    for server in servers:
        server.close()


@pytest.fixture(autouse=True)
def _one_short_try(monkeypatch, tmp_path, authority):
    """One try, also after a 429; the certificate is trusted; no proxy and no netrc of the machine."""
    monkeypatch.setattr(_http, "_TRY", LIMIT)
    monkeypatch.setattr(_http, "_BACKOFF", ())
    monkeypatch.setattr(_http, "_LIMITED", 1)
    monkeypatch.setenv("REQUESTS_CA_BUNDLE", str(authority.bundle))
    monkeypatch.setenv("NO_PROXY", "*")
    monkeypatch.setenv("NETRC", str(tmp_path / "netrc"))


class Clock:
    def now(self) -> datetime:
        return datetime.now(UTC)


def client(timer: Callable[[], float] = time.monotonic, session: requests.Session | None = None) -> Http:
    return Http(Clock(), timer=timer, session=session)


def timed(http: Http, url: str) -> tuple[Fetched, float]:
    start = time.monotonic()
    fetched = http.get_json(url)
    return fetched, time.monotonic() - start


def too_slow(fetched: Fetched, seconds: float) -> None:
    assert seconds < SOON
    assert fetched.reason is not None
    assert "took too long" in fetched.detail


SLOW = {
    "gzip header without end": Reply(message(200, GZIP_WITHOUT_END, "Content-Encoding: gzip", length=-1), drip=True),
    "headers byte by byte": Reply(b"HTTP/1.1 200 x\r\nX-Slow: ", drip=True),
    "status line byte by byte": Reply(b"HTTP/1.1 ", drip=True),
    "body of a known length": Reply(message(200, b"[", length=1000), drip=True),
    "body that ends with the connection": Reply(message(200, b"[1]", "Connection: close", length=-1), drip=True),
    "chunks": Reply(b"HTTP/1.1 200 x\r\nTransfer-Encoding: chunked\r\n\r\n7d0\r\n[", drip=True),
    "record of TLS byte by byte": Reply(b"\x17\x03\x03\x40\x00", drip=True, raw=True),
    "nothing": Reply(b""),
    "nothing after the first line": Reply(b"HTTP/1.1 200 x\r\n"),
    "nothing after the headers": Reply(message(200, b"", length=10)),
}


@pytest.mark.parametrize("reply", SLOW.values(), ids=SLOW.keys())
def test_no_answer_holds_a_try_longer_than_the_limit(serve, reply):
    fetched, seconds = timed(client(), serve(reply).url)
    too_slow(fetched, seconds)
    assert (fetched.reason, fetched.payload, fetched.download) == ("error", None, None)


@pytest.mark.parametrize("drip", [True, False], ids=["byte by byte", "silent"])
def test_a_slow_handshake_is_cut(serve, drip):
    too_slow(*timed(client(), serve(first=Reply(b"\x16\x03\x03\x40\x00", drip=drip, raw=True)).url))


@pytest.fixture
def connect(authority) -> Iterator[Callable[[Server, float], tuple[Any, Try]]]:
    """Makes a socket as those of the client, in a try of this thread that has begun."""
    sockets, before = [], current.set(None)

    def make(server: Server, timeout: float) -> tuple[Any, Try]:
        plain = socket.create_connection(server.listener.getsockname(), timeout=timeout)
        context = Adapter()._context(str(authority.bundle))
        sockets.append(context.wrap_socket(plain, server_hostname="127.0.0.1"))
        now = Try(time.monotonic, LIMIT)
        now.start()
        current.set(now)
        return sockets[-1], now

    yield make
    current.reset(before)
    for sock in sockets:
        sock.close()


def test_what_the_server_does_not_read_is_cut(serve, connect):
    sock, now = connect(serve(), 5.0)

    def fill() -> None:
        while True:  # until the buffers of the connection are full
            sock.send(bytes(1_000_000))

    start = time.monotonic()
    with pytest.raises(SlowError):
        fill()
    assert time.monotonic() - start < SOON
    assert isinstance(now.fault, SlowError)
    assert sock.gettimeout() == 5.0


def test_a_socket_whose_read_failed_gives_nothing_more(serve, connect):
    sock, now = connect(serve(Reply(OK, delay=LIMIT / 2)), LIMIT / 4)
    sock.sendall(b"GET / HTTP/1.1\r\n\r\n")
    assert sock.recv(10) == b""
    assert type(now.fault) is TimeoutError  # that of the socket: the try has time left
    time.sleep(LIMIT / 2)
    assert (sock.recv(10), sock.recv_into(bytearray(10))) == (b"", 0)
    assert sock.gettimeout() == LIMIT / 4


@pytest.mark.parametrize("status", [302, 503])
def test_headers_that_break_off_are_not_used_and_the_try_is_repeated(serve, monkeypatch, status):
    monkeypatch.setattr(_http, "_BACKOFF", (0.0,))
    broken = Reply(f"HTTP/1.1 {status} x\r\nLocation: /v2\r\nRetry-After: 300\r\nX: ".encode(), reset=True)
    server = serve(broken, Reply(message(200, OK)))
    assert client().get_json(server.url).payload == OK_JSON
    assert server.requests == ["/v1", "/v1"]


def test_an_error_whose_body_is_cut_keeps_no_part_of_it(serve):
    fetched = client().get_json(serve(Reply(message(400, OK, length=-1))).url)
    assert (fetched.reason, fetched.status, fetched.error_body) == ("error", 400, None)
    assert "took too long" in fetched.detail


@pytest.mark.parametrize("reset", [True, False], ids=["reset", "cut"])
def test_a_header_that_breaks_off_tells_no_parameter(serve, caplog, reset):
    # urllib3 warns of headers that it cannot read, with the whole address
    server = serve(Reply(b"HTTP/1.1 200 x\r\nX-Brok", reset=reset))
    assert client().get_json(server.url, {"key": "invented-secret-value"}).reason == "error"
    assert "invented-secret-value" not in caplog.text


@pytest.mark.parametrize(("status", "reason"), [(429, "rate_limit"), (451, "geo")])
def test_a_status_is_kept_when_the_connection_is_cut(serve, status, reason):
    server = serve(Reply(message(status, b"[", "Retry-After: 300", length=1000), drip=True))
    fetched, seconds = timed(client(), server.url)
    too_slow(fetched, seconds)
    assert (fetched.reason, fetched.status, fetched.error_body) == (reason, status, None)


def test_the_wait_of_a_429_whose_headers_came_whole_holds(serve):
    http = client()
    server = serve(Reply(message(429, b"[", "Retry-After: 300", length=1000), drip=True))
    http.get_json(server.url)
    assert "rate limited until" in http.get_json(server.url).detail


def test_redirects_count_within_one_try(serve):
    moved = Reply(message(302, b"", "Location: /v2"), delay=0.3)
    server = serve(moved, Reply(message(200, OK), delay=0.3))  # each alone is within the limit
    fetched, seconds = timed(client(), server.url)
    too_slow(fetched, seconds)


def test_a_redirect_followed_by_a_slow_answer(serve):
    server = serve(Reply(message(302, b"", "Location: /v2")), SLOW["headers byte by byte"])
    too_slow(*timed(client(), server.url))


@pytest.mark.parametrize("limit", [LIMIT, 300.0])
def test_a_packed_answer_works_and_its_connection_is_used_again(serve, monkeypatch, limit):
    monkeypatch.setattr(_http, "_TRY", limit)
    server = serve(Reply(message(200, gzip.compress(OK), "Content-Encoding: gzip")))
    http = client()
    assert [http.get_json(server.url).payload for _ in range(3)] == [OK_JSON] * 3
    assert server.connections == 1


def test_a_connection_that_was_cut_is_not_used_again(serve):
    server = serve(SLOW["body of a known length"], Reply(message(200, OK)))
    http = client()
    assert http.get_json(server.url).reason == "error"
    assert http.get_json(server.url).payload == OK_JSON
    assert server.connections == 2


def late_client(passed: list[float]) -> Http:
    """A client for which the time of the first try is over when the headers of its answer are there."""
    session = requests.Session()
    session.hooks["response"].append(lambda response, **_: passed.append(1000))
    return client(lambda: float(sum(passed[:1])), session)


def test_an_answer_that_is_there_before_the_limit_is_not_spoiled(serve):
    server = serve(Reply(message(200, OK)))
    http = late_client([])
    assert [http.get_json(server.url).payload for _ in range(2)] == [OK_JSON] * 2
    assert server.connections == 1


def test_a_slow_answer_on_a_connection_used_again_is_cut(serve):
    server = serve(Reply(message(200, OK)), SLOW["headers byte by byte"])
    http = client()
    assert http.get_json(server.url).payload == OK_JSON
    too_slow(*timed(http, server.url))
    assert server.connections == 1


@pytest.mark.parametrize("probe", [True, False], ids=["probed", "taken as alive"])
def test_a_connection_cut_after_a_whole_answer_is_not_used_again(serve, monkeypatch, probe):
    monkeypatch.setattr(_http, "_BACKOFF", (0.0,))
    if not probe:  # urllib3 asks the socket whether it is still up; what it says must not decide
        monkeypatch.setattr(urllib3.connection.HTTPConnection, "is_connected", property(lambda connection: True))
    chunks = b"HTTP/1.1 200 x\r\nTransfer-Encoding: chunked\r\n\r\n%x\r\n%b\r\n0\r\n" % (len(OK), OK)
    server = serve(Reply(chunks), Reply(message(200, OK)))  # the empty line at the end of the chunks never comes
    http = client()
    assert [http.get_json(server.url).payload for _ in range(3)] == [OK_JSON] * 3
    assert (server.connections, len(server.requests)) == (2, 3)


def test_a_cut_answer_that_does_not_say_its_length_is_not_taken(serve):
    server = serve(Reply(message(200, OK, "Connection: close", length=-1), close=True))
    fetched = late_client([]).get_json(server.url)
    assert (fetched.payload, fetched.download) == (None, None)  # for all that can be told, the cut ended it
    assert "took too long" in fetched.detail


@pytest.mark.parametrize(("status", "reason"), [(429, "rate_limit"), (451, "geo")])
def test_a_status_is_kept_when_the_headers_are_cut(serve, status, reason):
    server = serve(Reply(f"HTTP/1.1 {status} x\r\nRetry-After: 300\r\nX: ".encode(), drip=True))
    http = client()
    fetched, seconds = timed(http, server.url)
    too_slow(fetched, seconds)
    assert (fetched.reason, fetched.status) == (reason, status)
    if status == 429:  # headers that were cut say nothing for sure: the wait is the default one
        assert http._wait is not None
        assert http._wait[2] == 10


@pytest.mark.parametrize(("status", "reason"), [(429, "rate_limit"), (451, "geo"), (200, "error"), (302, "error")])
def test_a_status_is_kept_when_the_connection_is_reset_in_the_headers(serve, status, reason):
    server = serve(Reply(f"HTTP/1.1 {status} x\r\nRetry-After: 300\r\nX: ".encode(), reset=True))
    http = client()
    fetched = http.get_json(server.url)
    assert (fetched.reason, fetched.status, fetched.payload) == (reason, status, None)
    assert "too long" not in fetched.detail
    if status == 429:
        assert http._wait is not None
        assert http._wait[2] == 10


def test_a_body_without_a_length_that_is_reset_is_not_taken(serve):
    server = serve(Reply(message(200, OK, "Connection: close", length=-1), reset=True))
    fetched = client().get_json(server.url)
    assert (fetched.reason, fetched.payload, fetched.status) == ("error", None, 200)


@pytest.mark.parametrize("status", [429, 418])
def test_other_threads_stop_while_the_body_of_a_429_is_read(serve, status):
    http = client()
    server = serve(Reply(message(status, b"[", "Retry-After: 300", length=1000), drip=True))
    reading = threading.Thread(target=http.get_json, args=(server.url,))
    reading.start()
    time.sleep(LIMIT / 2)
    detail, still = http.get_json(server.url).detail, reading.is_alive()
    reading.join()
    assert "rate limited until" in detail
    assert (still, len(server.requests)) == (True, 1)


def test_the_wait_for_the_turn_counts_within_the_try(serve):
    http = client()
    others = threading.Timer(SOON, http._lock.release)

    def busy(response: requests.Response, **_: object) -> None:  # other threads have their turn first
        http._lock.acquire()
        others.start()

    http.session.hooks["response"].append(busy)
    fetched, seconds = timed(http, serve(Reply(message(302, b"", "Location: /v2")), Reply(message(200, OK))).url)
    others.join()
    too_slow(fetched, seconds)
    assert seconds < SOON - LIMIT  # not when the turn came


def test_the_session_of_a_client_keeps_its_own_timeout_outside_a_try(serve):
    session = client().session
    assert session.get(serve(Reply(message(200, OK))).url, timeout=5).json() == OK_JSON
    with pytest.raises(requests.ReadTimeout):
        session.get(serve(SLOW["nothing"]).url, timeout=0.1)


def test_a_certificate_that_is_not_trusted_is_refused(serve, monkeypatch):
    server = serve(Reply(message(200, OK)))
    monkeypatch.delenv("REQUESTS_CA_BUNDLE")
    fetched = client().get_json(server.url)
    assert (fetched.reason, fetched.payload, fetched.status) == ("error", None, None)
    assert "SSLError" in fetched.detail
    assert server.requests == []


def test_a_certificate_of_another_host_is_refused(serve, monkeypatch):
    server = serve(Reply(message(200, OK)), first=Reply(CONNECTED))
    through_proxy(monkeypatch, server)
    assert "SSLError" in client().get_json("https://other.example.invalid/v1").detail
    assert server.requests == []


def test_a_session_that_trusts_every_certificate_still_works(serve, monkeypatch):
    monkeypatch.delenv("REQUESTS_CA_BUNDLE")
    session = requests.Session()
    session.verify = False
    with pytest.warns(urllib3.exceptions.InsecureRequestWarning):
        assert client(session=session).get_json(serve(Reply(message(200, OK))).url).payload == OK_JSON


@pytest.mark.parametrize("sessions_own", [False, True], ids=["default", "given"])
def test_a_plain_session_of_the_caller_is_cut_too(serve, sessions_own):
    session = requests.Session() if sessions_own else None
    too_slow(*timed(client(session=session), serve(SLOW["headers byte by byte"]).url))


def through_proxy(monkeypatch, server: Server, scheme: str = "http") -> str:
    """Make a server the proxy of the system; an address to ask for through it."""
    monkeypatch.delenv("NO_PROXY")
    monkeypatch.delenv("no_proxy", raising=False)
    monkeypatch.setenv("HTTPS_PROXY", server.url.removesuffix("/v1").replace("https", scheme))
    return "https://api.example.invalid/v1"


@pytest.mark.parametrize("scheme", ["http", "https"])
def test_the_proxy_of_the_system_still_works(serve, monkeypatch, scheme):
    server = serve(Reply(message(200, OK)), first=Reply(CONNECTED), outer=scheme == "https")
    http, url = client(), through_proxy(monkeypatch, server, scheme)
    assert [http.get_json(url).payload for _ in range(2)] == [OK_JSON] * 2
    assert server.connections == 1


@pytest.mark.parametrize("scheme", ["http", "https"])
@pytest.mark.parametrize("slow", ["headers byte by byte", "body of a known length", "nothing"])
def test_a_slow_answer_through_a_proxy_is_cut(serve, monkeypatch, scheme, slow):
    server = serve(SLOW[slow], first=Reply(CONNECTED), outer=scheme == "https")
    too_slow(*timed(client(), through_proxy(monkeypatch, server, scheme)))
    assert len(server.requests) == 1


def test_a_proxy_that_takes_the_time_of_a_try_ends_it(serve, monkeypatch):
    server = serve(Reply(message(200, OK)), first=Reply(CONNECTED, delay=LIMIT * 1.5))
    too_slow(*timed(client(), through_proxy(monkeypatch, server)))
    assert server.requests == []


def test_a_slow_proxy_that_speaks_tls_is_cut(serve, monkeypatch):
    server = serve(SLOW["headers byte by byte"])
    too_slow(*timed(client(), through_proxy(monkeypatch, server, "https")))


def test_only_the_loopback_is_open_to_tests(blocked_requests):
    proxy = {"https": "http://proxy.invalid:3128"}  # a loopback address through it would leave the machine
    local = {"https": "http://127.0.0.1:9"}  # a proxy of this machine leads anywhere
    for url, proxies in [
        ("https://api.example.invalid/v1", None),
        ("https://127.0.0.1:1/v1", proxy),
        ("https://api.example.invalid/v1", local),
        ("https://127.0.0.1:9/v1", None),  # no server of this test
    ]:
        with pytest.raises(AssertionError, match="without the mark live"):
            requests.get(url, timeout=1, proxies=proxies)
    blocked_requests.clear()
