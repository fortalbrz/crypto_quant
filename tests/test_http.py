"""The HTTP client of the providers. A real ``requests.Session`` sends to a scripted adapter; no test waits."""

from __future__ import annotations

import gzip
import hashlib
import io
import logging
import math
import socket
import threading
import time
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from email.message import Message
from email.utils import format_datetime
from types import SimpleNamespace
from typing import Any, NamedTuple

import pytest
import requests
import urllib3
import urllib3.connection
from requests.adapters import BaseAdapter, HTTPAdapter

import crypto_quant
from crypto_quant.providers._http import Fetched, Http
from tests.config_samples import SHIPPED

URL = "https://api.example.invalid/v1/items"
OK = b'{"items": [1, 2]}'
OK_JSON = {"items": [1, 2]}
START = datetime(2026, 1, 5, 12, tzinfo=UTC)
SECRET = "invented-secret-value"
REAL_SEND = HTTPAdapter.send  # taken at import, before the fixture that blocks it


class Clock:
    def __init__(self) -> None:
        self.time = START
        self.passed = 0.0  # what a timer counts: setting the clock does not change it

    def now(self) -> datetime:
        return self.time

    def advance(self, seconds: float) -> None:
        self.passed += seconds
        self.set(seconds)

    def set(self, seconds: float) -> None:
        self.time += timedelta(seconds=seconds)


class Body(io.BytesIO):
    """A body that takes time to arrive, comes in pieces, or breaks on the way."""

    def __init__(self, data: bytes, clock: Clock, answer: Answer) -> None:
        super().__init__(data)
        self.clock, self.answer, self.asked = clock, answer, []

    def read(self, size: int | None = -1) -> bytes:
        self.asked.append(size)
        if self.answer.fault:
            raise self.answer.fault
        if self.answer.piece:
            size = self.answer.piece
        data = super().read(size)
        if data:
            self.clock.advance(self.answer.seconds)
        return data

    def read1(self, size: int | None = -1) -> bytes:
        return self.read(size)


class Answer(NamedTuple):
    status: int = 200
    body: bytes = OK
    headers: dict[str, str] = {}
    seconds: float = 0.0  # that each piece of the body takes
    fault: BaseException | None = None
    piece: int = 0  # bytes that come at once; 0 is all
    before: Any = None  # what happens while the headers are awaited


class Sent(NamedTuple):
    url: str
    headers: dict[str, str]
    timeout: Any
    proxies: dict[str, str]
    passed: float


class Script(BaseAdapter):
    def __init__(self, steps: tuple[Answer | BaseException, ...], clock: Clock) -> None:
        super().__init__()
        self.steps, self.clock, self.calls, self.bodies = list(steps), clock, [], []
        self.raws = []  # held, or the garbage collector closes what the client forgot

    def send(self, request, stream=False, timeout=None, verify=True, cert=None, proxies=None):
        self.calls.append(
            Sent(str(request.url), dict(request.headers), timeout, dict(proxies or {}), self.clock.passed)
        )
        step = self.steps.pop(0) if len(self.steps) > 1 else self.steps[0]  # the last step repeats
        if isinstance(step, BaseException):
            raise step
        if step.before:
            step.before()
        self.bodies.append(Body(step.body, self.clock, step))
        raw = urllib3.HTTPResponse(
            body=self.bodies[-1],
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
        self.raws.append(raw)
        return HTTPAdapter().build_response(request, raw)

    def close(self) -> None:
        pass


class Scripted(NamedTuple):
    http: Http
    slept: list[float]
    calls: list[Sent]
    clock: Clock
    bodies: list[Body]

    def get(self, url: str = URL, params: Any = None) -> Fetched:
        return self.http.get_json(url, params)


def scripted(*steps: Answer | BaseException, limits: dict[str, Any] | None = None, **options: Any) -> Scripted:
    """A client with the shipped limits but these."""
    clock, slept = Clock(), []

    def sleep(seconds: float) -> None:
        slept.append(seconds)
        clock.advance(seconds)

    adapter = Script(steps or (Answer(),), clock)
    session = requests.Session()
    session.mount("https://", adapter)
    held = replace(SHIPPED, **limits or {})
    http = Http(clock, held, session=session, sleep=sleep, timer=lambda: clock.passed, **options)
    return Scripted(http, slept, adapter.calls, clock, adapter.bodies)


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


@pytest.mark.parametrize(("sign", "value"), [(b"", math.inf), (b"-", -math.inf)])
def test_an_integer_too_long_to_read_spoils_its_own_place_only(sign, value):
    body = b'{"a": 1, "b": ' + sign + b"9" * 5000 + b"}"
    assert scripted(Answer(200, body)).get().payload == {"a": 1, "b": value}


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
    assert client.get().reason == "error"
    assert len(client.calls) == 8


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


@pytest.mark.parametrize("fault", [ValueError, RuntimeError, KeyError])
def test_a_fault_of_ours_is_not_tried_again(fault, caplog):
    caplog.set_level(logging.DEBUG, logger="crypto_quant")
    client = scripted(fault(f"{URL}?key={SECRET}"))
    fetched = client.get()
    assert (fetched.reason, len(client.calls), client.slept) == ("error", 1, [])
    traced = [record.getMessage() for record in caplog.records if record.levelno == logging.DEBUG]
    assert any("Traceback" in message and fault.__name__ in message for message in traced)
    assert SECRET not in fetched.detail + caplog.text


def test_a_fault_of_the_network_leaves_no_traceback(caplog):
    caplog.set_level(logging.DEBUG, logger="crypto_quant")
    scripted(OSError()).get()
    assert "Traceback" not in caplog.text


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


@pytest.mark.parametrize("pace", [0, -1.0, float("nan")])
def test_a_pace_that_is_not_positive_is_refused(pace):
    with pytest.raises(ValueError, match="per_second"):
        Http(Clock(), SHIPPED, venue_per_second=pace)
    with pytest.raises(ValueError, match="per_second"):
        Http(Clock(), replace(SHIPPED, requests_per_second=pace))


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


def test_redirects_count_within_one_try_of_an_adapter_that_cannot_be_cut():
    client = scripted(Answer(302, headers={"Location": "/v2"}, before=lambda: client.clock.advance(300)), Answer())
    assert client.get().payload == OK_JSON
    assert (len(client.calls), client.slept) == (2, [1])  # the second hop was not sent in the first try
    assert client.calls[1].url == URL


@pytest.mark.parametrize("left", [50, 150], ids=["too long", "in time"])
def test_a_wait_of_the_venue_between_two_redirects_counts_within_the_try(left):
    def meanwhile() -> None:
        client.clock.advance(300 - left)
        client.http._hold(100, closed=False)  # as the answer to another thread

    client = scripted(Answer(302, headers={"Location": "/v2"}, before=meanwhile), Answer())
    assert client.get().payload == OK_JSON
    assert client.slept == ([1, pytest.approx(99)] if left < 100 else [100])  # the wait of a fault, then what is left
    assert client.calls[1].url == (URL if left < 100 else URL.replace("v1/items", "v2"))


def test_a_pace_that_is_longer_than_a_try_ends_it():
    client = scripted(Answer(302, headers={"Location": "/v2"}), Answer(), venue_per_second=1 / 400)
    assert client.get().payload == OK_JSON
    assert client.slept == [1, pytest.approx(399)]


def test_a_fourth_redirect_is_not_followed():
    client = scripted(Answer(302, headers={"Location": "/again"}))
    assert client.get().reason == "error"
    assert len(client.calls) == 4
    three = [Answer(302, headers={"Location": "/again"})] * 3
    assert scripted(*three, Answer()).get().payload == OK_JSON


def test_a_redirect_that_makes_no_sense_does_not_raise():
    client = scripted(Answer(302, headers={"Location": "https://[bad"}))
    fetched = client.get()
    assert (fetched.reason, fetched.status, len(client.calls)) == ("error", 302, 1)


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
    client = scripted(Answer(429, headers={"Retry-After": "0"}), Answer(), venue_per_second=2)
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


# --- the wait that a venue asked for is remembered ---


@pytest.mark.parametrize("status", [429, 418])
def test_a_long_wait_is_remembered(status):
    client = scripted(Answer(status, headers={"Retry-After": "300"}), Answer())
    client.get()
    for wait in (0, 299):
        client.clock.advance(wait)
        fetched = client.get()
        assert (fetched.reason, fetched.status, fetched.download) == ("rate_limit", None, None)
        assert fetched.detail == "api.example.invalid/v1/items: rate limited until 2026-01-05T12:05:00+00:00"
    assert (len(client.calls), client.slept) == (1, [])
    client.clock.advance(1)
    assert client.get().payload == OK_JSON


def test_the_wait_after_the_last_try_is_remembered():
    client = scripted(*[Answer(429)] * 5, Answer())
    client.get()
    assert client.get().reason == "rate_limit"
    assert (len(client.calls), client.slept) == (5, [10] * 4)
    client.clock.advance(10)
    assert client.get().payload == OK_JSON


@pytest.mark.parametrize("status", [429, 503])
@pytest.mark.parametrize("value", ["86401", "99999999", "9" * 5000, "Fri, 31 Dec 9999 23:59:59 GMT"])
def test_an_absurd_wait_is_held_for_a_day(status, value):
    client = scripted(Answer(status, headers={"Retry-After": value}), Answer())
    client.get()
    client.clock.advance(86399)
    fetched = client.get()
    assert (fetched.reason, len(client.calls)) == ("rate_limit", 1)
    assert "rate limited until 2026-01-06T12:00:00+00:00" in fetched.detail
    client.clock.advance(1)
    assert client.get().payload == OK_JSON


def test_others_wait_with_the_one_that_waits_for_its_try():
    client = scripted(Answer(429, headers={"Retry-After": "7"}), Answer())
    other: list[Fetched] = []

    def sleep(seconds: float) -> None:
        client.slept.append(seconds)
        if len(client.slept) == 1:
            other.append(client.get())  # as another thread would, while this one waits
        else:
            client.clock.advance(seconds)

    client.http._sleep = sleep
    assert client.get().payload == OK_JSON
    assert other[0].payload == OK_JSON
    assert client.slept[:2] == [7, 7]
    assert [call.passed for call in client.calls][1:] == [pytest.approx(7), pytest.approx(7.2)]


def test_a_429_that_comes_during_the_wait_for_the_pace_holds_the_request():
    client = scripted()
    client.get()

    def sleep(seconds: float) -> None:
        if not client.slept:
            client.http._hold(7, closed=False)  # as the answer to another thread
        client.slept.append(seconds)
        client.clock.advance(seconds)

    client.http._sleep = sleep
    client.get()
    assert client.slept == [pytest.approx(0.2), pytest.approx(6.8)]
    assert client.calls[1].passed == pytest.approx(7)


def test_a_clock_that_jumps_back_blocks_no_longer_than_asked():
    client = scripted(Answer(429, headers={"Retry-After": "300"}), Answer())
    client.get()
    client.clock.set(-3600)
    assert client.get().reason == "rate_limit"
    client.clock.advance(300)
    assert client.get().payload == OK_JSON


def test_the_wait_is_counted_on_the_clock_given():
    client = scripted(Answer(429, headers={"Retry-After": "300"}), Answer())
    client.get()
    client.clock.set(300)
    assert client.get().payload == OK_JSON


@pytest.mark.parametrize("later", [Answer(), Answer(429, headers={"Retry-After": "1"})], ids=["200", "shorter"])
def test_a_later_answer_does_not_shorten_the_wait(later):
    def meanwhile() -> None:
        client.get()  # as another thread, whose answer comes first

    client = scripted(later._replace(before=meanwhile), Answer(429, headers={"Retry-After": "300"}), Answer())
    client.get()
    sent = len(client.calls)
    client.clock.advance(200)
    assert client.get().reason == "rate_limit"
    assert len(client.calls) == sent


# --- the limits of a try ---


MEBIBYTE = b'"' + b"a" * (1024 * 1024 - 2) + b'"'


def test_a_body_that_takes_too_long_is_a_fault():
    client = scripted(Answer(seconds=100, piece=4))
    fetched = client.get()
    assert (fetched.reason, fetched.status, fetched.download) == ("error", 200, None)
    assert "took too long" in fetched.detail
    assert (len(client.calls), client.slept) == (4, [1, 2, 4])
    assert len(client.bodies[0].asked) == 3  # no read is started after request_max_s


def test_headers_that_take_too_long_are_a_fault():
    slow = scripted(Answer(before=lambda: slow.clock.advance(300)), Answer())
    assert slow.get().payload == OK_JSON
    assert len(slow.calls) == 2


def test_an_answer_within_the_time_is_taken():
    assert scripted(Answer(seconds=59, piece=4)).get().payload == OK_JSON
    late = scripted(Answer(before=lambda: late.clock.advance(299)))
    assert late.get().payload == OK_JSON
    assert len(late.calls) == 1


@pytest.mark.parametrize("jump", [-86400, 86400])
def test_a_clock_that_is_set_during_a_try_does_no_harm(jump):
    client = scripted(Answer(before=lambda: client.clock.set(jump)))
    assert client.get().payload == OK_JSON
    assert len(client.calls) == 1


def test_a_body_at_the_size_limit_is_taken():
    assert len(MEBIBYTE) == 1024 * 1024
    assert scripted(Answer(body=MEBIBYTE), limits={"max_body_mb": 1}).get().reason is None


@pytest.mark.parametrize(
    "answer",
    [Answer(body=MEBIBYTE + b" "), Answer(body=gzip.compress(MEBIBYTE + b" "), headers={"Content-Encoding": "gzip"})],
    ids=["plain", "unpacked"],
)
def test_a_body_above_the_size_limit_is_not_tried_again(answer):
    client = scripted(answer, limits={"max_body_mb": 1})
    fetched = client.get()
    assert (fetched.reason, fetched.status, fetched.download) == ("error", 200, None)
    assert "too large" in fetched.detail
    assert (len(client.calls), client.slept) == (1, [])
    assert client.bodies[0].closed


def test_a_body_is_read_in_pieces():
    client = scripted(Answer(body=b'"' + b"a" * 500_000 + b'"'))
    assert client.get().payload == "a" * 500_000
    assert max(client.bodies[0].asked) <= 65536


@pytest.mark.parametrize(("status", "reason"), [(429, "rate_limit"), (451, "geo"), (400, "error")])
def test_a_4xx_body_above_the_limit_costs_only_the_error(status, reason):
    answer = Answer(status, MEBIBYTE + b" ", {"Retry-After": "300"})
    fetched = scripted(answer, limits={"max_body_mb": 1}).get()
    assert (fetched.reason, fetched.status, fetched.error_body) == (reason, status, None)


@pytest.mark.parametrize("answer", [Answer(500), Answer(302, headers={"Location": "/v2"})], ids=["500", "302"])
def test_every_response_is_closed(answer):
    client = scripted(answer)
    client.get()
    assert [body.closed for body in client.bodies] == [True] * len(client.calls)
    assert [body.asked for body in client.bodies] == [[]] * len(client.calls)  # nothing of them is read


@pytest.mark.parametrize(
    "wrap", [lambda hook: hook, lambda hook: [hook], lambda hook: (hook,)], ids=["function", "list", "tuple"]
)
def test_the_hooks_of_the_session_still_run(wrap):
    seen = []
    client = scripted()
    client.http.session.hooks = {"response": wrap(lambda response, **kwargs: seen.append(response.status_code))}
    assert client.get().payload == OK_JSON
    assert seen == [200]


@pytest.mark.parametrize("hooks", [{}, {"response": None}])
def test_a_session_without_hooks_works(hooks):
    client = scripted()
    client.http.session.hooks = hooks
    assert client.get().payload == OK_JSON


# --- each key of [http] ---


def test_retries():
    client = scripted(Answer(500), limits={"retries": 0})
    client.get()
    assert (len(client.calls), client.slept) == (1, [])
    client = scripted(Answer(503, headers={"Retry-After": "7"}), limits={"retries": 1})
    client.get()
    assert (len(client.calls), client.slept) == (2, [7])


def test_backoff_s():
    client = scripted(Answer(500), limits={"backoff_s": 3})
    client.get()
    assert client.slept == [3, 6, 12]


def test_the_backoff_grows_up_to_max_wait_s():
    client = scripted(Answer(500), limits={"max_wait_s": 5, "rate_limit_wait_s": 5, "backoff_s": 3})
    client.get()
    assert client.slept == [3, 5, 5]


def test_rate_limit_tries():
    client = scripted(Answer(429), limits={"rate_limit_tries": 2})
    client.get()
    assert (len(client.calls), client.slept) == (2, [10])


def test_rate_limit_wait_s():
    client = scripted(Answer(429), Answer(), limits={"rate_limit_wait_s": 4})
    assert client.get().payload == OK_JSON
    assert client.slept == [4]


def test_max_wait_s():
    client = scripted(Answer(429, headers={"Retry-After": "7"}), limits={"max_wait_s": 5, "rate_limit_wait_s": 5})
    assert client.get().reason == "rate_limit"
    assert (len(client.calls), client.slept) == (1, [])


def test_max_hold_s():
    client = scripted(Answer(429, headers={"Retry-After": "300"}), Answer(), limits={"max_hold_s": 200})
    client.get()
    client.clock.advance(199)
    assert client.get().reason == "rate_limit"
    client.clock.advance(1)
    assert client.get().payload == OK_JSON


def test_a_wait_above_both_limits_is_a_gap_at_once_when_they_are_equal():
    client = scripted(Answer(429, headers={"Retry-After": "9999"}), Answer(), limits={"max_hold_s": 120})
    assert client.get().reason == "rate_limit"
    assert (len(client.calls), client.slept) == (1, [])
    assert client.get().reason == "rate_limit"  # nobody waits with a call that has given up


def test_request_max_s():
    client = scripted(Answer(seconds=10, piece=4), limits={"request_max_s": 20, "retries": 0})
    fetched = client.get()
    assert "took too long" in fetched.detail
    assert len(client.bodies[0].asked) == 2


def test_the_session_sees_both_timeouts():
    client = scripted(limits={"connect_timeout_s": 7, "read_timeout_s": 8})
    client.get()
    assert client.calls[0].timeout == (7, 8)


@pytest.mark.parametrize(("file", "venue", "gap"), [(5, None, 0.2), (2, None, 0.5), (5, 1, 1), (0.5, 1, 2)], ids=str)
def test_the_slower_of_file_and_venue_is_the_pace(file, venue, gap):
    client = scripted(limits={"requests_per_second": file}, venue_per_second=venue)
    client.get()
    client.get()
    assert client.slept == [pytest.approx(gap)]


# --- a 503 that says how long ---


def test_a_503_waits_as_told_within_the_tries_of_a_server_error():
    client = scripted(Answer(503, headers={"Retry-After": "7"}))
    assert client.get().reason == "error"
    assert (len(client.calls), client.slept) == (4, [7, 7, 7])


def test_a_503_that_asks_for_too_long_is_a_gap_at_once():
    client = scripted(Answer(503, headers={"Retry-After": "121"}))
    fetched = client.get()
    assert (fetched.reason, fetched.status, len(client.calls), client.slept) == ("error", 503, 1, [])


def test_the_wait_of_a_503_is_remembered():
    client = scripted(Answer(503, headers={"Retry-After": "121"}), Answer())
    client.get()
    assert client.get().reason == "rate_limit"
    assert len(client.calls) == 1
    client.clock.advance(121)
    assert client.get().payload == OK_JSON


@pytest.mark.parametrize(("status", "value"), [(503, None), (503, "soon"), (500, "7"), (502, "121")])
def test_other_server_errors_keep_their_waits(status, value):
    client = scripted(Answer(status, headers={} if value is None else {"Retry-After": value}))
    client.get()
    assert client.slept == [1, 2, 4]


# --- the real adapter, with the socket replaced ---


class Wire:
    """A socket that gives the answers in turn, byte for byte; no network."""

    def __init__(self, answers: list[bytes]) -> None:
        self.answers, self.connections = answers, 0

    def makefile(self, *args: Any, **kwargs: Any) -> io.BytesIO:
        return io.BytesIO(self.answers.pop(0) if len(self.answers) > 1 else self.answers[0])

    def sendall(self, data: bytes) -> None: ...

    def settimeout(self, seconds: float) -> None: ...

    def close(self) -> None: ...


def wired(monkeypatch, *answers: bytes) -> tuple[Http, list[float], Wire]:
    wire, slept, clock = Wire(list(answers)), [], Clock()

    def connect(connection: Any) -> None:
        wire.connections += 1
        connection.sock, connection.is_verified = wire, True

    def sleep(seconds: float) -> None:
        slept.append(seconds)
        clock.advance(seconds)

    monkeypatch.setattr(HTTPAdapter, "send", REAL_SEND)
    monkeypatch.setenv("NO_PROXY", "*")
    monkeypatch.setattr(urllib3.connection.HTTPSConnection, "connect", connect)
    monkeypatch.setattr(urllib3.connection.HTTPConnection, "is_connected", property(lambda connection: True))
    return Http(clock, SHIPPED, sleep=sleep, timer=lambda: clock.passed), slept, wire


def message(status: int, body: bytes, *headers: str, length: int | None = None, close: bool = True) -> bytes:
    size = len(body) if length is None else length
    lines = [f"HTTP/1.1 {status} x", f"Content-Length: {size}", *headers, *(["Connection: close"] if close else [])]
    return "\r\n".join([*lines, "", ""]).encode() + body


@pytest.mark.parametrize(("status", "reason", "calls"), [(429, "rate_limit", 5), (451, "geo", 1)])
def test_a_status_is_kept_when_its_body_breaks_off(monkeypatch, status, reason, calls):
    http, slept, wire = wired(monkeypatch, message(status, b"ab", "Retry-After: 100", length=10))
    fetched = http.get_json(URL)
    assert (fetched.reason, fetched.status, fetched.error_body) == (reason, status, None)
    assert (wire.connections, slept) == (calls, [100] * (calls - 1))


def test_a_redirect_is_followed_when_its_body_breaks_off(monkeypatch):
    moved = message(302, b"ab", "Location: /v2", length=10)
    http, _, wire = wired(monkeypatch, moved, message(200, OK))
    assert http.get_json(URL).payload == OK_JSON
    assert wire.connections == 2


@pytest.mark.parametrize(
    "answer",
    [message(200, b"[1", length=10), b"HTTP/1.1 200 x\r\nTransfer-Encoding: chunked\r\n\r\n9\r\n[1"],
    ids=["length", "chunked"],
)
def test_a_200_whose_body_breaks_off_is_tried_again(monkeypatch, answer):
    http, slept, _ = wired(monkeypatch, answer)
    fetched = http.get_json(URL)
    assert (fetched.reason, fetched.status, fetched.download) == ("error", 200, None)
    assert slept == [1, 2, 4]


@pytest.mark.parametrize("chunked", [False, True])
def test_a_large_packed_body_arrives_whole(monkeypatch, chunked):
    text = "".join(str(number) for number in range(100_000))
    packed = gzip.compress(f'"{text}"'.encode())
    if chunked:
        head = b"HTTP/1.1 200 x\r\nContent-Encoding: gzip\r\nTransfer-Encoding: chunked\r\nConnection: close\r\n\r\n"
        answer = head + f"{len(packed):x}\r\n".encode() + packed + b"\r\n0\r\n\r\n"
    else:
        answer = message(200, packed, "Content-Encoding: gzip")
    http, _, _ = wired(monkeypatch, answer)
    assert http.get_json(URL).payload == text


def test_a_connection_is_used_again(monkeypatch):
    http, _, wire = wired(monkeypatch, message(200, OK, close=False))
    assert [http.get_json(URL).payload for _ in range(3)] == [OK_JSON] * 3
    assert wire.connections == 1


def real(monkeypatch, address: Any, connect: Any = None) -> Fetched:
    monkeypatch.setattr(HTTPAdapter, "send", REAL_SEND)
    monkeypatch.setenv("NO_PROXY", "*")
    monkeypatch.setattr(socket, "getaddrinfo", address)
    if connect:
        monkeypatch.setattr(socket.socket, "connect", connect)
    return Http(Clock(), SHIPPED, sleep=lambda seconds: None).get_json(URL)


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
    assert Http(Clock(), SHIPPED, sleep=lambda seconds: None).get_json(URL).reason == "error"
    assert blocked_requests == [URL] * 2  # not tried again: it is no fault of the network
    blocked_requests.clear()


def test_live_tests_are_left_out_unless_asked(pytestconfig):
    assert [mark for mark in pytestconfig.getini("markers") if mark.startswith("live:")]
    assert "not live" in " ".join(pytestconfig.getini("addopts"))


@pytest.mark.parametrize("seconds", [604801, 1e300, float("inf"), float("nan")])
def test_a_max_hold_s_that_no_wait_can_have_is_refused(seconds):
    with pytest.raises(ValueError, match="max_hold_s"):
        Http(Clock(), replace(SHIPPED, max_hold_s=seconds))
