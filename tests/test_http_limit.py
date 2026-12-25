"""The time limit of a try, against a real socket on 127.0.0.1. The timer runs fast: 300 s pass in half a second.

Only TLS is left out: the connection of urllib3 is told not to wrap its socket. A server stops by itself after two
seconds, so a test ends then even when nothing cuts the connection.
"""

from __future__ import annotations

import gzip
import socket
import threading
import time
from collections.abc import Callable, Iterator
from datetime import UTC, datetime
from typing import Any, NamedTuple

import pytest
import requests
import urllib3.connection

from crypto_quant.providers import _http, _limit
from crypto_quant.providers._http import Fetched, Http

FAST = 600  # times faster than time: the connection is cut after 0.4 s
SOON = 1.2  # seconds within which a call must end that the limit ends
LIFE = 2.0  # seconds after which a server stops
OK = b'{"items": [1, 2]}'
OK_JSON = {"items": [1, 2]}
GZIP_WITHOUT_END = b"\x1f\x8b\x08\x08" + bytes(6)  # a header whose file name has not ended


class Reply(NamedTuple):
    data: bytes
    drip: bool = False  # then a byte every 0.02 s until the server stops
    delay: float = 0.0
    close: bool = False  # after the data


def message(status: int, body: bytes, *headers: str, length: int | None = None) -> bytes:
    lines = [f"HTTP/1.1 {status} x", *([] if length == -1 else [f"Content-Length: {length or len(body)}"]), *headers]
    return "\r\n".join([*lines, "", ""]).encode() + body


class Server:
    """Answers each request that comes with the next reply; the last one repeats."""

    def __init__(self, *replies: Reply) -> None:
        self.replies, self.connections, self.stopped = list(replies), 0, threading.Event()
        self.listener = socket.create_server(("127.0.0.1", 0))
        self.listener.settimeout(0.05)
        self.url = f"https://127.0.0.1:{self.listener.getsockname()[1]}/v1"
        self.end = time.monotonic() + LIFE
        self.threads = [threading.Thread(target=self.accept)]
        self.threads[0].start()

    def accept(self) -> None:
        while not self.stopped.is_set() and time.monotonic() < self.end:
            try:
                connection, _ = self.listener.accept()
            except TimeoutError:
                continue
            self.connections += 1
            self.threads.append(threading.Thread(target=self.serve, args=(connection,)))
            self.threads[-1].start()

    def serve(self, connection: socket.socket) -> None:
        connection.settimeout(0.05)
        received = b""
        with connection:
            while not self.stopped.is_set() and time.monotonic() < self.end:
                try:
                    if b"\r\n\r\n" not in received:
                        data = connection.recv(4096)
                        if not data:
                            return
                        received += data
                        continue
                    received = received.partition(b"\r\n\r\n")[2]
                    reply = self.replies.pop(0) if len(self.replies) > 1 else self.replies[0]
                    self.stopped.wait(reply.delay)
                    connection.sendall(reply.data)
                    while reply.drip and not self.stopped.wait(0.02) and time.monotonic() < self.end:
                        connection.sendall(b"a")
                    if reply.drip or reply.close:
                        return
                except TimeoutError:
                    continue
                except OSError:
                    return

    def close(self) -> None:
        self.stopped.set()
        for thread in self.threads:  # the first one accepts and may add others
            thread.join()
        self.listener.close()


@pytest.fixture
def serve(local_ports) -> Iterator[Callable[..., Server]]:
    servers: list[Server] = []

    def start(*replies: Reply) -> Server:
        servers.append(Server(*replies))
        local_ports.add(servers[-1].listener.getsockname()[1])
        return servers[-1]

    yield start
    for server in servers:
        server.close()


@pytest.fixture(autouse=True)
def _plain_sockets(monkeypatch):
    """One try, also after a 429; no proxy of the machine, and no TLS; no thread of a try is left."""

    def connect(connection: Any) -> None:
        connection.sock = connection._new_conn()
        if connection._tunnel_host:
            connection._tunnel()
        connection.is_verified = True

    monkeypatch.setattr(urllib3.connection.HTTPSConnection, "connect", connect)
    monkeypatch.setattr(_http, "_BACKOFF", ())
    monkeypatch.setattr(_http, "_LIMITED", 1)
    monkeypatch.setenv("NO_PROXY", "*")
    before = set(threading.enumerate())
    yield
    assert [t.name for t in set(threading.enumerate()) - before if t.name.startswith("crypto-quant")] == []


class Clock:
    def now(self) -> datetime:
        return datetime.now(UTC)


def client(timer: Callable[[], float] = lambda: time.monotonic() * FAST) -> Http:
    return Http(Clock(), timer=timer)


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
}


@pytest.mark.parametrize("reply", SLOW.values(), ids=SLOW.keys())
def test_no_answer_holds_a_try_longer_than_the_limit(serve, reply):
    fetched, seconds = timed(client(), serve(reply).url)
    too_slow(fetched, seconds)
    assert (fetched.reason, fetched.payload, fetched.download) == ("error", None, None)


def test_a_silent_server_is_told_as_too_slow(serve, monkeypatch):
    monkeypatch.setattr(_http, "_TIMEOUT", (5.0, 0.6))  # only the read timeout ends a silent read on Windows
    fetched, seconds = timed(client(), serve(Reply(b"HTTP/1.1 200 x\r\n", delay=0)).url)
    too_slow(fetched, seconds)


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


def test_a_packed_answer_works_and_its_connection_is_used_again(serve):
    server = serve(Reply(message(200, gzip.compress(OK), "Content-Encoding: gzip")))
    http = client(time.monotonic)
    assert [http.get_json(server.url).payload for _ in range(3)] == [OK_JSON] * 3
    assert server.connections == 1


def test_a_connection_that_was_cut_is_not_used_again(serve):
    server = serve(SLOW["body of a known length"], Reply(message(200, OK)))
    http = client()
    assert http.get_json(server.url).reason == "error"
    assert http.get_json(server.url).payload == OK_JSON
    assert server.connections == 2


def test_a_cut_after_the_answer_is_complete_spoils_nothing(serve, monkeypatch):
    passed = [0.0]
    cut_during_the_body(monkeypatch, passed, before=False)
    server = serve(Reply(message(200, OK)))
    http = client(lambda: passed[0])
    assert [http.get_json(server.url).payload for _ in range(2)] == [OK_JSON] * 2
    assert server.connections == 1  # it was back in the pool before the cut, and the cut left it alone


def test_a_slow_answer_on_a_connection_used_again_is_cut(serve):
    server = serve(Reply(message(200, OK)), SLOW["headers byte by byte"])
    http = client()
    assert http.get_json(server.url).payload == OK_JSON
    too_slow(*timed(http, server.url))
    assert server.connections == 1


def cut_during_the_body(monkeypatch, passed: list[float], *, before: bool) -> None:
    """Let the time of a try pass just before or just after its body is read, and wait for the cut."""
    read = Http._body

    def body(http: Http, response: requests.Response, watch: Any) -> bytearray:
        found = None if before else read(http, response, watch)
        if not passed[0]:  # only the first try
            passed[0] = 1000
            end = time.monotonic() + 1
            while not watch.cut and time.monotonic() < end:
                time.sleep(0.01)
            assert watch.cut
        return read(http, response, watch) if found is None else found

    monkeypatch.setattr(Http, "_body", body)


@pytest.mark.parametrize("probe", [True, False], ids=["probed", "taken as alive"])
def test_a_connection_cut_after_its_bytes_came_is_not_used_again(serve, monkeypatch, probe):
    if not probe:  # urllib3 asks the socket whether it is still up; a cut one must not depend on what it says
        monkeypatch.setattr(urllib3.connection.HTTPConnection, "is_connected", property(lambda connection: True))
    passed = [0.0]
    cut_during_the_body(monkeypatch, passed, before=True)
    server = serve(Reply(message(200, OK)))
    http = client(lambda: passed[0])
    assert [http.get_json(server.url).payload for _ in range(3)] == [OK_JSON] * 3
    assert server.connections == 2  # the cut one is replaced, and its successor is used again


def test_a_cut_answer_that_does_not_say_its_length_is_not_taken(serve, monkeypatch):
    passed = [0.0]
    cut_during_the_body(monkeypatch, passed, before=False)
    server = serve(Reply(message(200, OK, "Connection: close", length=-1), close=True))
    fetched = client(lambda: passed[0]).get_json(server.url)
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


def test_a_retry_after_is_not_trusted_when_the_cut_came_with_the_headers(serve):
    passed = [0.0]

    def late(response: requests.Response, **_: object) -> None:
        passed[0] = 1000
        watch = _limit._current.watch
        assert watch is not None
        end = time.monotonic() + 1
        while not watch.cut and time.monotonic() < end:
            time.sleep(0.01)

    http = client(lambda: passed[0])
    http.session.hooks["response"].append(late)
    http.get_json(serve(Reply(message(429, b"", "Retry-After: 3"))).url)
    assert http._wait is not None
    assert http._wait[2] == 10


@pytest.mark.parametrize("sessions_own", [False, True], ids=["default", "given"])
def test_a_plain_session_of_the_caller_is_cut_too(serve, sessions_own):
    session = requests.Session() if sessions_own else None
    http = Http(Clock(), session=session, timer=lambda: time.monotonic() * FAST)
    too_slow(*timed(http, serve(SLOW["headers byte by byte"]).url))


def through_proxy(monkeypatch, server: Server) -> None:
    monkeypatch.delenv("NO_PROXY")
    monkeypatch.delenv("no_proxy", raising=False)
    monkeypatch.setenv("HTTPS_PROXY", server.url.removesuffix("/v1").replace("https", "http"))


def test_the_proxy_of_the_system_still_works(serve, monkeypatch):
    server = serve(Reply(b"HTTP/1.1 200 OK\r\n\r\n"), Reply(message(200, OK)))
    through_proxy(monkeypatch, server)
    assert client(time.monotonic).get_json("https://api.example.invalid/v1").payload == OK_JSON
    assert server.connections == 1


@pytest.mark.parametrize(
    "replies",
    [[SLOW["headers byte by byte"]], [Reply(b"HTTP/1.1 200 OK\r\n\r\n"), SLOW["body of a known length"]]],
    ids=["CONNECT", "answer"],
)
def test_a_slow_proxy_is_cut(serve, monkeypatch, replies):
    through_proxy(monkeypatch, serve(*replies))
    too_slow(*timed(client(), "https://api.example.invalid/v1"))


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
