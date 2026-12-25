"""The time limit of a try, over TLS against a real socket on 127.0.0.1. A try takes at most 0.4 s here, not 300 s.

The certificates are made during the test. A server stops by itself after some seconds, so a test ends then even when
nothing cuts the connection. A test that needs more than the end of the try gives it more time, for a busy machine.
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
from crypto_quant.providers._limit import SlowError, Try, current

LIMIT = 0.4  # seconds that a try may take
ROOM = 1.0  # the same, where a part of the answer must come before the end
PLENTY = 30.0  # the same, where the end must not come
SOON = 3.0  # seconds within which a call must end that the limit ends
LIFE = 5.0  # seconds after which a server stops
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

    ``first`` is the answer to what comes before TLS: the request to a proxy, or the start of the handshake. ``outer`` is the TLS of a proxy that speaks it itself: all is packed once more.
    """

    def __init__(
        self,
        tls: ssl.SSLContext,
        *replies: Reply,
        first: Reply | None = None,
        outer: ssl.SSLContext | None = None,
        life: float = LIFE,
    ) -> None:
        self.tls, self.replies, self.first, self.outer = tls, list(replies), first, outer
        self.connections, self.stopped = 0, threading.Event()
        self.requests: list[str] = []  # their paths
        self.clients: list[bool] = []  # whether each came with a certificate of the client
        self.listener = socket.create_server(("127.0.0.1", 0))
        self.listener.settimeout(0.05)
        self.url = f"https://127.0.0.1:{self.listener.getsockname()[1]}/v1"
        self.end = time.monotonic() + life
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
            connection = self.outer.wrap_socket(connection, server_side=True)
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
            received = b""
            while self.alive():
                if b"\r\n\r\n" in received:
                    self.requests.append(received.split()[1].decode())
                    self.clients.append(bool(connection.getpeercert()))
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
            self.stopped.wait(0.3)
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
    client: Path  # a certificate for a client, which the servers know


def make_authority(folder: Path) -> Authority:
    made, tls = trustme.CA(), ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    made.issue_cert("127.0.0.1", "api.example.invalid", "www.example.invalid").configure_cert(tls)
    made.configure_trust(tls)
    tls.verify_mode = ssl.CERT_OPTIONAL
    made.cert_pem.write_to_path(str(folder / "ca.pem"))
    made.issue_cert("client.example").private_key_and_cert_chain_pem.write_to_path(str(folder / "client.pem"))
    return Authority(tls, folder / "ca.pem", folder / "client.pem")


@pytest.fixture(scope="module")
def authority(tmp_path_factory) -> Authority:
    return make_authority(tmp_path_factory.mktemp("authority"))


@pytest.fixture(scope="module")
def stranger(tmp_path_factory) -> Authority:
    return make_authority(tmp_path_factory.mktemp("stranger"))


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
def test_a_slow_handshake_ends_with_its_timeout(serve, monkeypatch, drip):
    monkeypatch.setattr(_http, "_TIMEOUT", (LIMIT, 60.0))  # one for the whole handshake
    fetched, seconds = timed(client(), serve(first=Reply(b"\x16\x03\x03\x40\x00", drip=drip, raw=True)).url)
    assert (fetched.reason, fetched.status) == ("error", None)
    assert seconds < SOON


@pytest.mark.parametrize(
    ("timeout", "limit", "fault"),
    [(0.1, PLENTY, TimeoutError), (PLENTY, 0.1, SlowError)],
    ids=["its own timeout", "the end of the try"],
)
def test_a_socket_whose_read_failed_gives_nothing_more(serve, timeout, limit, fault):
    session = client().session
    with session.get(serve(Reply(message(200, OK), delay=0.4)).url, timeout=5, stream=True) as first:
        context = first.raw.connection.sock.context  # one that makes the sockets of the client
    plain = socket.create_connection(serve(Reply(OK, delay=0.4)).listener.getsockname(), timeout=5)
    now = Try(time.monotonic, limit)
    with context.wrap_socket(plain, server_hostname="127.0.0.1") as sock:
        sock.sendall(b"GET / HTTP/1.1\r\n\r\n")
        sock.settimeout(timeout)
        now.start()
        outside = current.set(now)
        now.in_headers = True
        assert sock.recv_into(bytearray(10)) == 0
        assert type(now.fault) is fault
        time.sleep(0.5)  # by now there is something to read
        assert sock.recv_into(bytearray(10)) == 0
        now.in_headers = False
        with pytest.raises(fault):
            sock.recv_into(bytearray(10))
        assert sock.gettimeout() == timeout
        current.reset(outside)


@pytest.mark.parametrize("status", [302, 503])
def test_headers_that_break_off_are_not_used_and_the_try_is_repeated(serve, monkeypatch, status):
    monkeypatch.setattr(_http, "_TRY", PLENTY)
    monkeypatch.setattr(_http, "_BACKOFF", (0.0,))
    broken = Reply(f"HTTP/1.1 {status} x\r\nLocation: /v2\r\nRetry-After: 300\r\nX: ".encode(), reset=True)
    server = serve(broken, Reply(message(200, OK)))
    assert client().get_json(server.url).payload == OK_JSON
    assert server.requests == ["/v1", "/v1"]


def test_an_error_whose_body_is_cut_keeps_no_part_of_it(serve, monkeypatch):
    monkeypatch.setattr(_http, "_TRY", ROOM)
    fetched = client().get_json(serve(Reply(message(400, OK, length=-1))).url)
    assert (fetched.reason, fetched.status, fetched.error_body) == ("error", 400, None)
    assert "took too long" in fetched.detail


@pytest.mark.parametrize("reset", [True, False], ids=["reset", "cut"])
def test_a_header_that_breaks_off_tells_no_parameter(serve, monkeypatch, caplog, reset):
    monkeypatch.setattr(_http, "_TRY", PLENTY if reset else ROOM)
    # urllib3 warns of headers that it cannot read, with the whole address
    server = serve(Reply(b"HTTP/1.1 200 x\r\nX-Brok", reset=reset))
    assert client().get_json(server.url, {"key": "invented-secret-value"}).reason == "error"
    assert "invented-secret-value" not in caplog.text


@pytest.mark.parametrize(("status", "reason"), [(429, "rate_limit"), (451, "geo")])
def test_a_status_is_kept_when_the_connection_is_cut(serve, monkeypatch, status, reason):
    monkeypatch.setattr(_http, "_TRY", ROOM)
    server = serve(Reply(message(status, b"[", "Retry-After: 300", length=1000), drip=True))
    fetched, seconds = timed(client(), server.url)
    too_slow(fetched, seconds)
    assert (fetched.reason, fetched.status, fetched.error_body) == (reason, status, None)


def test_the_wait_of_a_429_whose_headers_came_whole_holds(serve, monkeypatch):
    monkeypatch.setattr(_http, "_TRY", ROOM)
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


@pytest.mark.parametrize("limit", [PLENTY, 300.0])  # less, and more than the read timeout
def test_a_packed_answer_works_and_its_connection_is_used_again(serve, monkeypatch, limit):
    monkeypatch.setattr(_http, "_TRY", limit)
    server = serve(Reply(message(200, gzip.compress(OK), "Content-Encoding: gzip")))
    http = client()
    assert [http.get_json(server.url).payload for _ in range(3)] == [OK_JSON] * 3
    assert server.connections == 1


def test_a_connection_that_was_cut_is_not_used_again(serve, monkeypatch):
    server = serve(SLOW["body of a known length"], Reply(message(200, OK)))
    http = client()
    assert http.get_json(server.url).reason == "error"
    monkeypatch.setattr(_http, "_TRY", PLENTY)
    assert http.get_json(server.url).payload == OK_JSON
    assert server.connections == 2


def late_client(passed: list[float]) -> Http:
    """A client for which the time of the first try is over when the headers of its answer are there."""
    session = requests.Session()
    session.hooks["response"].append(lambda response, **_: passed.append(1000))
    return client(lambda: float(sum(passed[:1])), session)


def test_an_answer_that_is_there_before_the_limit_is_not_spoiled(serve, monkeypatch):
    monkeypatch.setattr(_http, "_TRY", PLENTY)
    server = serve(Reply(message(200, OK)))
    http = late_client([])
    assert [http.get_json(server.url).payload for _ in range(2)] == [OK_JSON] * 2
    assert server.connections == 1


def test_a_slow_answer_on_a_connection_used_again_is_cut(serve, monkeypatch):
    monkeypatch.setattr(_http, "_TRY", PLENTY)
    server = serve(Reply(message(200, OK)), SLOW["headers byte by byte"])
    http = client()
    assert http.get_json(server.url).payload == OK_JSON
    monkeypatch.setattr(_http, "_TRY", LIMIT)
    too_slow(*timed(http, server.url))
    assert server.connections == 1


CHUNKS = b"HTTP/1.1 200 x\r\nTransfer-Encoding: chunked\r\n\r\n%x\r\n%b\r\n0\r\n" % (len(OK), OK)


@pytest.mark.parametrize("probe", [True, False], ids=["probed", "taken as alive"])
@pytest.mark.parametrize(
    ("data", "status"),
    [
        (CHUNKS, 200),
        *((f"HTTP/1.1 {status} x\r\nContent-Length: 0\r\nX: ".encode(), status) for status in (302, 404, 503)),
    ],
    ids=["whole answer", "302", "404", "503"],
)
def test_a_connection_cut_when_nothing_of_the_body_is_missing_is_not_used_again(
    serve, monkeypatch, data, status, probe
):
    if not probe:  # urllib3 asks the socket whether it is still up; what it says must not decide
        monkeypatch.setattr(urllib3.connection.HTTPConnection, "is_connected", property(lambda connection: True))
    monkeypatch.setattr(_http, "_TRY", ROOM)
    server = serve(Reply(data), Reply(message(200, OK)))  # the empty line at the end never comes
    http = client()
    first = http.get_json(server.url)
    assert (first.status, first.payload) == (status, OK_JSON if status == 200 else None)
    monkeypatch.setattr(_http, "_TRY", PLENTY)
    assert [http.get_json(server.url).payload for _ in range(2)] == [OK_JSON] * 2  # in one try each
    assert (server.connections, len(server.requests)) == (2, 3)


@pytest.mark.parametrize("reset", [True, False], ids=["reset", "cut"])
@pytest.mark.parametrize("data", [b"1234", b"[123", b""], ids=["number", "list", "nothing"])
@pytest.mark.parametrize("status", [200, 400])
def test_chunks_that_break_off_inside_a_size_are_not_taken(serve, monkeypatch, status, data, reset):
    # "0000", the start of "00000004", looks like the size 0 that ends the chunks
    monkeypatch.setattr(_http, "_TRY", PLENTY if reset else ROOM)
    chunks = b"".join([b"%08x\r\n%b\r\n" % (len(data), data)] if data else []) + b"0000"
    head = f"HTTP/1.1 {status} x\r\nTransfer-Encoding: chunked\r\n\r\n".encode()
    fetched = client().get_json(serve(Reply(head + chunks, reset=reset)).url)
    assert (fetched.reason, fetched.status) == ("error", status)
    assert (fetched.payload, fetched.error_body, fetched.download) == (None, None, None)
    assert "without JSON" not in fetched.detail
    assert ("took too long" in fetched.detail) is not reset


def test_a_cut_answer_that_does_not_say_its_length_is_not_taken(serve, monkeypatch):
    monkeypatch.setattr(_http, "_TRY", PLENTY)
    server = serve(Reply(message(200, OK, "Connection: close", length=-1), close=True))
    fetched = late_client([]).get_json(server.url)
    assert (fetched.payload, fetched.download) == (None, None)  # for all that can be told, the cut ended it
    assert "took too long" in fetched.detail


@pytest.mark.parametrize(("status", "reason"), [(429, "rate_limit"), (451, "geo")])
def test_a_status_is_kept_when_the_headers_are_cut(serve, monkeypatch, status, reason):
    monkeypatch.setattr(_http, "_TRY", ROOM)
    server = serve(Reply(f"HTTP/1.1 {status} x\r\nRetry-After: 300\r\nX: ".encode(), drip=True))
    http = client()
    fetched, seconds = timed(http, server.url)
    too_slow(fetched, seconds)
    assert (fetched.reason, fetched.status) == (reason, status)
    if status == 429:  # headers that were cut say nothing for sure: the wait is the default one
        assert http._wait is not None
        assert http._wait[2] == 10


@pytest.mark.parametrize(("status", "reason"), [(429, "rate_limit"), (451, "geo"), (200, "error"), (302, "error")])
def test_a_status_is_kept_when_the_connection_is_reset_in_the_headers(serve, monkeypatch, status, reason):
    monkeypatch.setattr(_http, "_TRY", PLENTY)
    server = serve(Reply(f"HTTP/1.1 {status} x\r\nRetry-After: 300\r\nX: ".encode(), reset=True))
    http = client()
    fetched = http.get_json(server.url)
    assert (fetched.reason, fetched.status, fetched.payload) == (reason, status, None)
    assert "too long" not in fetched.detail
    if status == 429:
        assert http._wait is not None
        assert http._wait[2] == 10


def test_a_body_without_a_length_that_is_reset_is_not_taken(serve, monkeypatch):
    monkeypatch.setattr(_http, "_TRY", PLENTY)
    server = serve(Reply(message(200, OK, "Connection: close", length=-1), reset=True))
    fetched = client().get_json(server.url)
    assert (fetched.reason, fetched.payload, fetched.status) == ("error", None, 200)


@pytest.mark.parametrize("status", [429, 418])
def test_other_threads_stop_while_the_body_of_a_429_is_read(serve, monkeypatch, status):
    monkeypatch.setattr(_http, "_TRY", ROOM)
    http = client()
    server = serve(Reply(message(status, b"[", "Retry-After: 300", length=1000), drip=True))
    reading = threading.Thread(target=http.get_json, args=(server.url,))
    reading.start()
    while http._wait is None and reading.is_alive():
        time.sleep(0.01)
    detail, still = http.get_json(server.url).detail, reading.is_alive()
    reading.join()
    assert "rate limited until" in detail
    assert (still, len(server.requests)) == (True, 1)


def test_the_wait_for_the_turn_counts_within_the_try(serve, monkeypatch):
    monkeypatch.setattr(_http, "_TRY", ROOM)
    http, longer = client(), 2.5 * ROOM
    others = threading.Timer(longer, http._lock.release)

    def busy(response: requests.Response, **_: object) -> None:  # other threads have their turn first
        http._lock.acquire()
        others.start()

    http.session.hooks["response"].append(busy)
    fetched, seconds = timed(http, serve(Reply(message(302, b"", "Location: /v2")), Reply(message(200, OK))).url)
    others.cancel()
    too_slow(fetched, seconds)
    assert seconds < longer  # not when the turn came


def test_the_session_of_a_client_keeps_its_own_timeout_outside_a_try(serve):
    session = client().session
    assert session.get(serve(Reply(message(200, OK))).url, timeout=5).json() == OK_JSON
    with pytest.raises(requests.ReadTimeout):
        session.get(serve(SLOW["nothing"]).url, timeout=(5, 0.1))


def test_a_certificate_that_is_not_trusted_is_refused(serve, monkeypatch):
    monkeypatch.setattr(_http, "_TRY", PLENTY)
    server = serve(Reply(message(200, OK)))
    monkeypatch.delenv("REQUESTS_CA_BUNDLE")
    fetched = client().get_json(server.url)
    assert (fetched.reason, fetched.payload, fetched.status) == ("error", None, None)
    assert "SSLError" in fetched.detail
    assert server.requests == []


def test_a_certificate_of_another_host_is_refused(serve, monkeypatch):
    monkeypatch.setattr(_http, "_TRY", PLENTY)
    server = serve(Reply(message(200, OK)), first=Reply(CONNECTED))
    through_proxy(monkeypatch, server)
    assert "SSLError" in client().get_json("https://other.example.invalid/v1").detail
    assert server.requests == []


def test_a_session_that_trusts_every_certificate_still_works(serve, monkeypatch):
    monkeypatch.setattr(_http, "_TRY", PLENTY)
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
def test_the_proxy_of_the_system_still_works(serve, monkeypatch, authority, scheme):
    monkeypatch.setattr(_http, "_TRY", PLENTY)
    server = serve(Reply(message(200, OK)), first=Reply(CONNECTED), outer=authority.tls if scheme == "https" else None)
    http, url = client(), through_proxy(monkeypatch, server, scheme)
    assert [http.get_json(url).payload for _ in range(2)] == [OK_JSON] * 2
    assert server.connections == 1


@pytest.mark.parametrize(
    ("scheme", "slow"),
    [("http", "headers byte by byte"), ("http", "nothing"), ("http", "body of a known length"),
     ("https", "body of a known length")],  # through TLS in TLS the time is looked at between two reads of the body
)  # fmt: skip
def test_a_slow_answer_through_a_proxy_is_cut(serve, monkeypatch, authority, scheme, slow):
    server = serve(SLOW[slow], first=Reply(CONNECTED), outer=authority.tls if scheme == "https" else None)
    too_slow(*timed(client(), through_proxy(monkeypatch, server, scheme)))


def test_a_proxy_that_takes_the_time_of_a_try_ends_it(serve, monkeypatch):
    server = serve(Reply(message(200, OK)), first=Reply(CONNECTED, delay=LIMIT * 1.5))
    too_slow(*timed(client(), through_proxy(monkeypatch, server)))


# --- what is trusted and shown, with plain requests as the measure ---


class Target(NamedTuple):
    server: Server
    url: str
    proxies: dict[str, str]


@pytest.fixture(params=["direct", "http", "https"])
def targets(request, serve, authority) -> list[Target]:
    """Two hosts, through a proxy or not; no connection is used twice."""
    reply = Reply(message(200, OK, "Connection: close"), close=True)
    if request.param == "direct":
        return [Target(server, server.url, {}) for server in (serve(reply, life=60.0), serve(reply, life=60.0))]
    server = serve(reply, first=Reply(CONNECTED), outer=authority.tls if request.param == "https" else None, life=60.0)
    proxies = {"https": server.url.removesuffix("/v1").replace("https", request.param)}
    return [Target(server, f"https://{name}.example.invalid/v1", proxies) for name in ("api", "www")]


def outcomes(session: requests.Session, steps: list[tuple[Target, Any, Any]]) -> list[str]:
    found = []
    for (server, url, proxies), verify, cert in steps:
        try:
            session.get(url, proxies=proxies, verify=verify, cert=cert, timeout=20).close()
        except requests.ConnectionError:  # of TLS, also with a proxy
            found.append("refused")
        else:
            found.append("client shown" if server.clients[-1] else "no client")
    return found


@pytest.mark.filterwarnings("ignore::urllib3.exceptions.InsecureRequestWarning")
def test_what_one_request_trusts_another_does_not(targets, authority, stranger):
    right, wrong = str(authority.bundle), str(stranger.bundle)
    steps = [(target, verify, None) for verify in (right, wrong, False, wrong, right, wrong) for target in targets]
    found = outcomes(client().session, steps)
    assert found == outcomes(requests.Session(), steps)
    assert found == ["refused" if verify == wrong else "no client" for _, verify, _ in steps]


@pytest.mark.filterwarnings("ignore::urllib3.exceptions.InsecureRequestWarning")
@pytest.mark.parametrize("start", ["nothing checked", "both trusted", "host trusted"])
def test_a_proxy_that_speaks_tls_must_be_trusted_by_each_request(serve, authority, stranger, tmp_path, start):
    host, both = str(authority.bundle), str(tmp_path / "both.pem")
    Path(both).write_bytes(authority.bundle.read_bytes() + stranger.bundle.read_bytes())
    server = serve(
        Reply(message(200, OK, "Connection: close"), close=True), first=Reply(CONNECTED), outer=stranger.tls, life=60.0
    )
    target = Target(server, "https://api.example.invalid/v1", {"https": server.url.removesuffix("/v1")})
    first = {"nothing checked": False, "both trusted": both, "host trusted": host}[start]
    steps = [(target, verify, None) for verify in (first, host, both, False, host)]
    found = outcomes(client().session, steps)
    assert found == outcomes(requests.Session(), steps)
    assert found == ["refused" if verify == host else "no client" for _, verify, _ in steps]


@pytest.mark.filterwarnings("ignore::urllib3.exceptions.InsecureRequestWarning")
@pytest.mark.parametrize("verified", [True, False])
def test_a_certificate_of_the_client_is_shown_only_when_given(targets, authority, verified):
    verify, shown = str(authority.bundle) if verified else False, str(authority.client)
    order = [(0, None), (0, shown), (0, None), (1, None), (1, shown), (1, None), (0, None)]
    steps = [(targets[which], verify, cert) for which, cert in order]
    found = outcomes(client().session, steps)
    assert found == outcomes(requests.Session(), steps)
    assert found == ["client shown" if cert else "no client" for _, cert in order]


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
