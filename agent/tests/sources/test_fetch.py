"""Fetching web pages without reaching anything private (architecture §5.12, F10.1)."""

import gzip
import threading
from collections.abc import Callable, Iterator
from http.server import BaseHTTPRequestHandler, HTTPServer

import httpx
import pytest

import sources.fetch
from sources import SourceError
from sources.fetch import PageFetcher, is_public_address

PUBLIC = "93.184.215.14"
type Handler = Callable[[httpx.Request], httpx.Response]


def _ok(request: httpx.Request) -> httpx.Response:
    return httpx.Response(200, html="<p>Rates</p>")


def _fetcher(
    handler: Handler = _ok, addresses: list[str] | None = None, slept: list[float] | None = None
) -> PageFetcher:
    return PageFetcher(
        resolve=lambda host, port: addresses or [PUBLIC],
        transport=httpx.MockTransport(handler),
        sleep=(slept if slept is not None else []).append,
    )


@pytest.mark.parametrize(
    "address",
    [
        "10.0.0.1",
        "172.16.5.4",
        "192.168.1.1",
        "127.0.0.1",
        "0.0.0.0",  # noqa: S104 - an address to refuse, not to bind
        "169.254.169.254",
        "100.64.0.1",
        "224.0.0.1",
        "255.255.255.255",
        "::1",
        "::",
        "fe80::1",
        "fe80::1%en0",
        "fc00::1",
        "fd00:ec2::254",
        "ff02::1",
        "::ffff:127.0.0.1",
        "::ffff:8.8.8.8",
        "64:ff9b::7f00:1",
        "64:ff9b::808:808",
        "64:ff9b:1::1",
        "2002:7f00:1::",
        "2001::1",
        "not an address",
    ],
)
def test_addresses_that_are_not_plainly_public_are_refused(address: str) -> None:
    assert is_public_address(address) is False


@pytest.mark.parametrize("address", [PUBLIC, "8.8.8.8", "2606:4700:4700::1111"])
def test_public_addresses_are_allowed(address: str) -> None:
    assert is_public_address(address) is True


@pytest.mark.parametrize(
    "url", ["file:///etc/passwd", "ftp://example.com/x", "gopher://example.com", "data:,x", "rates"]
)
def test_only_http_and_https_are_fetched(url: str) -> None:
    with pytest.raises(SourceError, match="http"):
        _fetcher().fetch(url)


def test_a_page_is_returned_with_its_address_and_type() -> None:
    page = _fetcher().fetch("https://example.com/rates")

    assert page.url == "https://example.com/rates"
    assert page.content == b"<p>Rates</p>"
    assert page.mime_type == "text/html"


def test_one_private_address_among_public_ones_refuses_the_fetch() -> None:
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return _ok(request)

    with pytest.raises(SourceError, match="private"):
        _fetcher(handler, [PUBLIC, "10.0.0.1"]).fetch("https://example.com/")
    assert requests == []


def test_the_connection_goes_to_the_checked_address_under_the_original_name() -> None:
    answers = iter([[PUBLIC], ["127.0.0.1"]])
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return _ok(request)

    fetcher = PageFetcher(
        resolve=lambda host, port: next(answers), transport=httpx.MockTransport(handler)
    )
    fetcher.fetch("https://example.com:8443/rates?week=50")

    assert seen[0].url == f"https://{PUBLIC}:8443/rates?week=50"
    assert seen[0].headers["Host"] == "example.com:8443"
    assert seen[0].extensions["sni_hostname"] == "example.com"


def test_redirects_are_followed_and_checked_the_same_way() -> None:
    def resolve(host: str, port: int) -> list[str]:
        return {"example.com": [PUBLIC], "www.example.com": ["8.8.8.8"]}.get(host, ["127.0.0.1"])

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/start":
            return httpx.Response(302, headers={"Location": "https://www.example.com/end"})
        if request.url.path == "/inside":
            return httpx.Response(302, headers={"Location": "http://127.0.0.1/admin"})
        if request.url.path == "/file":
            return httpx.Response(302, headers={"Location": "file:///etc/passwd"})
        if request.url.path == "/loop":
            return httpx.Response(302, headers={"Location": "/loop"})
        assert request.url.host == "8.8.8.8"
        return _ok(request)

    fetcher = PageFetcher(resolve=resolve, transport=httpx.MockTransport(handler))

    assert fetcher.fetch("https://example.com/start").url == "https://www.example.com/end"
    with pytest.raises(SourceError, match="private"):
        fetcher.fetch("https://example.com/inside")
    with pytest.raises(SourceError, match="http"):
        fetcher.fetch("https://example.com/file")
    with pytest.raises(SourceError, match="redirects too many times"):
        fetcher.fetch("https://example.com/loop")


def test_timeouts_and_server_errors_are_retried_with_growing_waits() -> None:
    outcomes = iter([503, None, 200])
    slept: list[float] = []

    def handler(request: httpx.Request) -> httpx.Response:
        status = next(outcomes)
        if status is None:
            raise httpx.ReadTimeout("slow", request=request)
        return httpx.Response(status, text="Rates")

    assert _fetcher(handler, slept=slept).fetch("https://example.com/").content == b"Rates"
    assert len(slept) == 2
    assert slept[1] > slept[0] > 0


def test_a_page_that_keeps_failing_is_a_plain_error() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused", request=request)

    with pytest.raises(SourceError, match=r"^The source page could not be reached\.$"):
        _fetcher(handler).fetch("https://example.com/")


def test_a_client_error_is_not_retried() -> None:
    calls: list[int] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(1)
        return httpx.Response(404)

    with pytest.raises(SourceError, match=r"could not be reached.*404"):
        _fetcher(handler).fetch("https://example.com/")
    assert len(calls) == 1


def test_a_name_that_does_not_resolve_is_a_plain_error() -> None:
    def resolve(host: str, port: int) -> list[str]:
        raise OSError("no such host")

    with pytest.raises(SourceError, match="could not be reached"):
        PageFetcher(resolve=resolve, sleep=lambda _: None).fetch("https://nope.example/")


def test_the_size_limit_counts_decompressed_bytes(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sources.fetch, "MAX_FETCH_BYTES", 1000)
    body = gzip.compress(b"0" * 5000)
    assert len(body) < 1000

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=body, headers={"Content-Encoding": "gzip"})

    with pytest.raises(SourceError, match="too large"):
        _fetcher(handler).fetch("https://example.com/")


@pytest.fixture
def slow_server() -> Iterator[int]:
    """A local server that sends one byte at a time, never finishing; yields its port."""
    stop = threading.Event()

    class Drip(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            self.send_response(200)
            self.end_headers()
            while not stop.wait(0.02):
                try:
                    self.wfile.write(b"x")
                    self.wfile.flush()
                except OSError:
                    return

        def log_message(self, format: str, *args: object) -> None:
            pass

    server = HTTPServer(("127.0.0.1", 0), Drip)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield server.server_port
    stop.set()
    server.shutdown()
    server.server_close()


class _ToLocal(httpx.BaseTransport):
    """Send what was addressed to a public address to a local port over a real connection."""

    def __init__(self, port: int) -> None:
        self._port = port
        self._real = httpx.HTTPTransport()

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        request.url = request.url.copy_with(host="127.0.0.1", port=self._port)
        return self._real.handle_request(request)


def test_a_page_that_never_finishes_runs_into_the_time_limit(
    slow_server: int, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(sources.fetch, "FETCH_DEADLINE_SECONDS", 0.2, raising=False)
    fetcher = PageFetcher(
        resolve=lambda host, port: [PUBLIC], transport=_ToLocal(slow_server), sleep=lambda _: None
    )

    with pytest.raises(SourceError, match="could not be reached"):
        fetcher.fetch("http://example.com/")


def test_the_default_resolver_and_transport_refuse_this_computer(slow_server: int) -> None:
    with pytest.raises(SourceError, match="private"):
        PageFetcher().fetch(f"http://localhost:{slow_server}/")
