"""The HTTP client of the providers. A real ``requests.Session`` sends to a scripted adapter; no test waits."""

from __future__ import annotations

import gzip
import hashlib
import io
import logging
import socket
import threading
import time
from datetime import UTC, datetime, timedelta
from email.message import Message
from email.utils import format_datetime
from types import SimpleNamespace
from typing import Any, NamedTuple

import pytest
import requests
import urllib3
from requests.adapters import BaseAdapter, HTTPAdapter

import crypto_quant
from crypto_quant.providers._http import Fetched, Http

URL = "https://api.example.invalid/v1/items"
OK = b'{"items": [1, 2]}'
OK_JSON = {"items": [1, 2]}
START = datetime(2026, 1, 5, 12, tzinfo=UTC)
SECRET = "invented-secret-value"
REAL_SEND = HTTPAdapter.send  # taken at import, before the fixture that blocks it


class Clock:
    def __init__(self) -> None:
        self.time = START

    def now(self) -> datetime:
        return self.time

    def advance(self, seconds: float) -> None:
        self.time += timedelta(seconds=seconds)


class Body(io.BytesIO):
    """A body that takes time to arrive, or breaks on the way."""

    def __init__(self, data: bytes, clock: Clock, seconds: float, fault: BaseException | None) -> None:
        super().__init__(data)
        self.clock, self.seconds, self.fault = clock, seconds, fault

    def read(self, size: int | None = -1) -> bytes:
        if self.fault:
            raise self.fault
        data = super().read(size)
        if data:
            self.clock.advance(self.seconds)
        return data


class Answer(NamedTuple):
    status: int = 200
    body: bytes = OK
    headers: dict[str, str] = {}
    seconds: float = 0.0
    fault: BaseException | None = None


class Sent(NamedTuple):
    url: str
    headers: dict[str, str]
    timeout: Any
    proxies: dict[str, str]


class Script(BaseAdapter):
    def __init__(self, steps: tuple[Answer | BaseException, ...], clock: Clock) -> None:
        super().__init__()
        self.steps, self.clock, self.calls = list(steps), clock, []

    def send(self, request, stream=False, timeout=None, verify=True, cert=None, proxies=None):
        self.calls.append(Sent(str(request.url), dict(request.headers), timeout, dict(proxies or {})))
        step = self.steps.pop(0) if len(self.steps) > 1 else self.steps[0]  # the last step repeats
        if isinstance(step, BaseException):
            raise step
        raw = urllib3.HTTPResponse(
            body=Body(step.body, self.clock, step.seconds, step.fault),
            headers=step.headers,
            status=step.status,
            preload_content=False,
            decode_content=False,
        )
        message = Message()
        for name, value in step.headers.items():
            message[name] = value
        # what http.client gives, and where the cookies are read from
        raw._original_response = SimpleNamespace(msg=message, isclosed=lambda: True, close=lambda: None)  # pyrefly: ignore[bad-assignment]
        return HTTPAdapter().build_response(request, raw)

    def close(self) -> None:
        pass


class Scripted(NamedTuple):
    http: Http
    slept: list[float]
    calls: list[Sent]
    clock: Clock

    def get(self, url: str = URL, params: Any = None) -> Fetched:
        return self.http.get_json(url, params)


def scripted(*steps: Answer | BaseException, **options: Any) -> Scripted:
    clock, slept = Clock(), []

    def sleep(seconds: float) -> None:
        slept.append(seconds)
        clock.advance(seconds)

    adapter = Script(steps or (Answer(),), clock)
    session = requests.Session()
    session.mount("https://", adapter)
    return Scripted(Http(clock, session=session, sleep=sleep, **options), slept, adapter.calls, clock)


@pytest.fixture(autouse=True)
def _no_real_netrc(tmp_path, monkeypatch):
    """No test reads the developer's .netrc."""
    monkeypatch.setenv("NETRC", str(tmp_path / "netrc"))


# --- answers that are no success ---


@pytest.mark.parametrize(
    ("status", "reason", "calls"),
    [(451, "geo", 1), (403, "geo", 1), (404, "error", 1), (400, "error", 1), (500, "error", 4), (503, "error", 4),
     (204, "error", 1), (304, "error", 1)],
)  # fmt: skip
def test_status_gives_a_reason(status, reason, calls):
    client = scripted(Answer(status, b""))
    fetched = client.get()
    assert (fetched.payload, fetched.reason, fetched.status, len(client.calls)) == (None, reason, status, calls)
    assert fetched.download is None
    assert str(status) in fetched.detail


def test_server_errors_are_tried_again_after_longer_waits():
    client = scripted(Answer(500))
    client.get()
    assert client.slept == [1, 2, 4]


def test_a_server_error_that_ends_gives_the_answer():
    client = scripted(Answer(502), Answer())
    assert client.get().payload == OK_JSON


def test_a_400_keeps_the_error_of_the_venue():
    fetched = scripted(Answer(400, b'{"error": {"code": -1121}}')).get()
    assert (fetched.reason, fetched.status) == ("error", 400)
    assert fetched.error_body == {"error": {"code": -1121}}


@pytest.mark.parametrize(("status", "body"), [(400, b"<html>"), (404, b""), (400, b"NaN"), (500, b'{"a": 1}')])
def test_no_error_body_without_the_json_of_a_4xx(status, body):
    assert scripted(Answer(status, body)).get().error_body is None


@pytest.mark.parametrize("body", [b"<html>", b"", b"NaN", b"[Infinity]", b'{"a": -Infinity}', b"null", b"[" * 100_000])
def test_a_200_without_json_is_tried_again(body):
    client = scripted(Answer(200, body))
    fetched = client.get()
    assert (fetched.payload, fetched.reason, fetched.status, len(client.calls)) == (None, "error", 200, 4)
    assert (fetched.download is None) == (body == b"")
    assert client.slept == [1, 2, 4]


@pytest.mark.parametrize("body", [b"[]", b"{}", b"0", b"false", b'""'])
def test_an_empty_value_is_a_payload(body):
    fetched = scripted(Answer(200, body)).get()
    assert fetched.reason is None
    assert fetched.payload is not None


# --- rate limits ---


@pytest.mark.parametrize("status", [429, 418])
def test_429_waits_as_told_then_goes_on(status):
    client = scripted(Answer(status, headers={"Retry-After": "7"}), Answer())
    assert client.get().payload == OK_JSON
    assert client.slept == [7]


@pytest.mark.parametrize("value", [None, "", "soon", "-5", "nan", "inf", "1_0", "Mon, 99 Foo 2026"])
def test_429_without_a_usable_wait_waits_ten_seconds(value):
    headers = {} if value is None else {"Retry-After": value}
    client = scripted(Answer(429, headers=headers), Answer())
    assert client.get().payload == OK_JSON
    assert client.slept == [10]


@pytest.mark.parametrize("usegmt", [True, False])  # "GMT", or "-0000" which gives a stamp without a zone
def test_a_wait_until_a_date_is_counted_from_the_clock(usegmt):
    stamp = START + timedelta(seconds=30)
    date = format_datetime(stamp if usegmt else stamp.replace(tzinfo=None), usegmt=usegmt)
    client = scripted(Answer(429, headers={"Retry-After": date}), Answer())
    assert client.get().payload == OK_JSON
    assert client.slept == [30]


def test_a_date_that_is_past_is_no_wait():
    client = scripted(Answer(429, headers={"Retry-After": "Thu, 01 Jan 2015 00:00:00 GMT"}), Answer())
    assert client.get().payload == OK_JSON
    assert client.slept == [pytest.approx(0.2)]  # only the pace


def test_429_without_an_end_becomes_a_gap():
    client = scripted(Answer(429))
    assert client.get().reason == "rate_limit"
    assert len(client.calls) == 5
    assert client.slept == [10] * 4


@pytest.mark.parametrize(
    "value", ["121", "2590125", "9" * 5000, format_datetime(START + timedelta(days=1), usegmt=True)]
)
def test_an_absurd_wait_is_a_gap_at_once(value):
    client = scripted(Answer(429, headers={"Retry-After": value}))
    assert client.get().reason == "rate_limit"
    assert (client.slept, len(client.calls)) == ([], 1)


def test_the_longest_wait_is_still_waited():
    client = scripted(Answer(429, headers={"Retry-After": "120"}), Answer())
    assert client.get().payload == OK_JSON
    assert client.slept == [120]


def test_mixed_failures_end():
    client = scripted(*[Answer(429), Answer(500)] * 10)
    assert client.get().reason in {"rate_limit", "error"}
    assert len(client.calls) <= 9


# --- faults ---


FAULTS = [
    requests.ConnectionError(f"{URL}?key={SECRET}"),
    requests.Timeout(),
    requests.exceptions.SSLError(),
    requests.exceptions.InvalidHeader(),
    urllib3.exceptions.ProtocolError(),
    urllib3.exceptions.LocationParseError("x"),
    urllib3.exceptions.ProxySchemeUnknown("x"),  # an AssertionError too
    OSError(),
    ValueError(),
    RuntimeError(),
]


@pytest.mark.parametrize("fault", FAULTS, ids=lambda fault: type(fault).__name__)
def test_faults_do_not_raise(fault):
    client = scripted(fault)
    fetched = client.get()
    assert (fetched.reason, fetched.status, fetched.payload, fetched.unknown_host) == ("error", None, None, False)
    assert fetched.download is None
    assert type(fault).__name__ in fetched.detail
    assert (len(client.calls), client.slept) == (4, [1, 2, 4])
    assert fetched.received_at == client.clock.now()


@pytest.mark.parametrize(
    "fault",
    [urllib3.exceptions.ProtocolError(), urllib3.exceptions.ReadTimeoutError(None, URL, SECRET), OSError(SECRET)],  # pyrefly: ignore[bad-argument-type]
    ids=lambda fault: type(fault).__name__,
)
def test_a_body_that_breaks_on_the_way_does_not_raise(fault):
    client = scripted(Answer(fault=fault))
    assert client.get().reason == "error"
    assert len(client.calls) == 4


def test_a_body_that_cannot_be_unpacked_does_not_raise():
    fetched = scripted(Answer(200, b"not gzip", {"Content-Encoding": "gzip"})).get()
    assert fetched.reason == "error"


def test_an_interrupt_is_not_swallowed():
    with pytest.raises(KeyboardInterrupt):
        scripted(KeyboardInterrupt()).get()


@pytest.mark.parametrize(
    ("url", "params", "error"),
    [
        ("http://api.example.invalid/v1", None, ValueError),
        ("api.example.invalid/v1", None, ValueError),
        ("https:///v1", None, ValueError),
        ("https://api.example.invalid:x/v1", None, ValueError),
        (None, None, TypeError),
        (URL, "a=1", TypeError),
        (URL, {"a": 1.5}, TypeError),
        (URL, {"a": True}, TypeError),
        (URL, {"a": None}, TypeError),
        (URL, {1: "a"}, TypeError),
    ],
)
def test_errors_of_the_caller_are_raised_at_once(url, params, error):
    client = scripted()
    with pytest.raises(error):
        client.get(url, params)
    assert client.calls == []


@pytest.mark.parametrize("per_second", [0, -1.0, float("nan")])
def test_a_pace_that_is_not_positive_is_refused(per_second):
    with pytest.raises(ValueError, match="per_second"):
        Http(Clock(), per_second=per_second)


# --- what is told ---


@pytest.mark.parametrize(
    "step",
    [Answer(500), Answer(429), Answer(451), Answer(400), Answer(200, b"x"), Answer(302), FAULTS[0]],
    ids=["500", "429", "451", "400", "not JSON", "302", "fault"],
)
def test_detail_and_log_hold_no_parameter(step, caplog):
    caplog.set_level(logging.DEBUG, logger="crypto_quant")
    client = scripted(step)
    fetched = client.get(URL + "?token=" + SECRET, {"key": SECRET})
    assert fetched.detail.startswith("api.example.invalid/v1/items: ")
    assert SECRET not in fetched.detail + caplog.text
    levels = [record.levelno for record in caplog.records if record.name.startswith("crypto_quant")]
    assert levels == [logging.INFO] * (len(client.calls) - 1) + [logging.WARNING]


def test_success_says_nothing(caplog):
    caplog.set_level(logging.DEBUG, logger="crypto_quant")
    assert scripted().get().detail == ""
    assert [record for record in caplog.records if record.name.startswith("crypto_quant")] == []


def test_user_agent_says_nothing_about_the_user():
    client = scripted()
    client.get(URL, {"symbol": "AAA", "limit": 2})
    assert client.calls[0].headers["User-Agent"] == f"crypto-quant/{crypto_quant.__version__}"
    assert client.calls[0].url == URL + "?symbol=AAA&limit=2"
    assert client.calls[0].timeout == (5, 60)


def test_the_download_is_recorded():
    client = scripted(Answer(seconds=3), terms_version="2026-01-01")
    fetched = client.get(URL + "?a=1", {"key": SECRET})
    download = fetched.download
    assert download is not None
    assert (download.bytes, download.sha256) == (len(OK), hashlib.sha256(OK).hexdigest())
    assert (download.url, download.terms_version, download.rows) == (URL, "2026-01-01", 0)
    assert fetched.received_at == download.retrieved_at == START + timedelta(seconds=3)
    assert (fetched.status, fetched.reason, fetched.error_body, fetched.unknown_host) == (200, None, None, False)


def test_the_download_of_a_body_without_json_has_the_time_of_the_answer():
    client = scripted(Answer(200, b"<html>"))

    def ticking() -> datetime:
        client.clock.advance(1)  # as a real clock, another stamp at each reading
        return client.clock.time

    client.clock.now = ticking
    fetched = client.get()
    assert fetched.download is not None
    assert fetched.received_at == fetched.download.retrieved_at


def test_the_download_is_that_of_the_body_unpacked():
    fetched = scripted(Answer(200, gzip.compress(OK), {"Content-Encoding": "gzip"})).get()
    assert fetched.payload == OK_JSON
    assert fetched.download is not None
    assert (fetched.download.bytes, fetched.download.sha256) == (len(OK), hashlib.sha256(OK).hexdigest())


# --- what the session must not do ---


def test_netrc_is_not_sent(tmp_path):
    (tmp_path / "netrc").write_text("machine api.example.invalid login invented password invented\n", encoding="ascii")
    assert requests.utils.get_netrc_auth(URL) == ("invented", "invented")  # requests would find it
    client = scripted(Answer(302, headers={"Location": "/v2"}), Answer())
    client.get()
    assert len(client.calls) == 2
    assert [call for call in client.calls if "Authorization" in call.headers] == []


def test_the_proxy_of_the_system_is_used(monkeypatch):
    monkeypatch.setenv("HTTPS_PROXY", "http://proxy.invalid:3128")
    monkeypatch.delenv("NO_PROXY", raising=False)
    monkeypatch.delenv("no_proxy", raising=False)
    client = scripted()
    client.get()
    assert client.calls[0].proxies["https"] == "http://proxy.invalid:3128"


def test_no_cookie_is_kept():
    client = scripted(Answer(headers={"Set-Cookie": "seen=1; Path=/"}), Answer())
    client.get()
    client.get()
    assert "Cookie" not in client.calls[1].headers


@pytest.mark.parametrize(
    "target",
    ["/v2/items?page=2", "items2", "https://api.example.invalid/v2", "https://API.example.invalid:443/v2"],
)
@pytest.mark.parametrize("status", [301, 302, 303, 307, 308])
def test_a_redirect_to_the_same_host_is_followed(target, status):
    client = scripted(Answer(status, headers={"Location": target}), Answer())
    fetched = client.get(URL, {"a": 1})
    assert fetched.payload == OK_JSON
    assert client.calls[1].url.startswith("https://api.example.invalid")
    assert "a=1" not in client.calls[1].url
    assert fetched.download is not None
    assert fetched.download.url == urllib3.util.parse_url(client.calls[1].url)._replace(query=None, port=None).url


@pytest.mark.parametrize(
    "target",
    [
        "https://other.example/v1",
        "http://api.example.invalid/v1",
        "https://api.example.invalid:444/v1",
        "//other.example/v1",
        "https://api.example.invalid.other.example/v1",
        "https://api.example.invalid@other.example/v1",
        "https://other.example\\@api.example.invalid/v1",
    ],
)
def test_a_redirect_elsewhere_is_not_followed(target):
    client = scripted(Answer(302, headers={"Location": target}), Answer())
    fetched = client.get()
    assert (fetched.reason, fetched.status, len(client.calls)) == ("error", 302, 1)


def test_a_fourth_redirect_is_not_followed():
    client = scripted(Answer(302, headers={"Location": "/again"}))
    assert client.get().reason == "error"
    assert len(client.calls) == 4
    three = [Answer(302, headers={"Location": "/again"})] * 3
    assert scripted(*three, Answer()).get().payload == OK_JSON


def test_a_redirect_that_makes_no_sense_does_not_raise():
    assert scripted(Answer(302, headers={"Location": "https://[bad"})).get().reason == "error"


# --- the pace ---


def test_pace():
    client = scripted()
    client.http._sleep = client.slept.append  # the clock stands still
    for _ in range(3):
        client.get()
    assert client.slept == [pytest.approx(0.2)] * 2


def test_no_wait_after_enough_time():
    client = scripted()
    client.get()
    client.clock.advance(1)
    client.get()
    assert client.slept == []


def test_retries_keep_the_pace():
    client = scripted(Answer(429, headers={"Retry-After": "0"}), Answer(), per_second=2)
    client.get()
    assert client.slept == [0.5]


def test_the_pace_survives_a_clock_that_jumps_back():
    client = scripted()
    client.get()
    client.clock.advance(-3600)
    client.get()
    assert client.slept == [pytest.approx(0.2)]


def test_the_pace_holds_from_two_threads():
    client, sleeping, together = scripted(), [], []

    def sleep(seconds: float) -> None:
        sleeping.append(seconds)
        together.append(len(sleeping))
        for _ in range(20):
            time.sleep(0)  # lets the other thread run; no wait
        client.clock.advance(seconds)
        sleeping.pop()

    client.http._sleep = sleep
    threads = [threading.Thread(target=lambda: [client.get() for _ in range(10)]) for _ in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert len(client.calls) == 20
    assert together == [1] * 19


# --- the real adapter, with the socket replaced ---


def real(monkeypatch, address: Any, connect: Any = None) -> Fetched:
    monkeypatch.setattr(HTTPAdapter, "send", REAL_SEND)
    monkeypatch.setenv("NO_PROXY", "*")
    monkeypatch.setattr(socket, "getaddrinfo", address)
    if connect:
        monkeypatch.setattr(socket.socket, "connect", connect)
    return Http(Clock(), sleep=lambda seconds: None).get_json(URL)


def test_a_name_that_cannot_be_resolved_is_told(monkeypatch):
    def unknown(*args, **kwargs):
        raise socket.gaierror(socket.EAI_NONAME, "no such name")

    fetched = real(monkeypatch, unknown)
    assert (fetched.reason, fetched.unknown_host) == ("error", True)


def test_a_refused_connection_is_not_an_unknown_host(monkeypatch):
    def refuse(*args):
        raise ConnectionRefusedError

    local = [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("127.0.0.1", 443))]
    fetched = real(monkeypatch, lambda *args, **kwargs: local, refuse)
    assert (fetched.reason, fetched.unknown_host) == ("error", False)
    assert "ConnectionError" in fetched.detail


# --- the block of the tests ---


def test_a_test_cannot_reach_the_network(blocked_requests):
    with pytest.raises(AssertionError, match="without the mark live"):
        requests.get(URL, timeout=1)
    assert Http(Clock(), sleep=lambda seconds: None).get_json(URL).reason == "error"
    assert blocked_requests == [URL] * 5
    blocked_requests.clear()


def test_live_tests_are_left_out_unless_asked(pytestconfig):
    assert [mark for mark in pytestconfig.getini("markers") if mark.startswith("live:")]
    assert "not live" in " ".join(pytestconfig.getini("addopts"))
