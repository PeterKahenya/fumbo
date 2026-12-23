"""Fetch web pages without letting a URL reach anything private (architecture §5.12).

The URL comes from a task and its redirects from anyone. Each host is resolved
once, every address it has must be public, and the connection goes to the address
that was checked, under the original host name. A DNS answer that changes between
the check and the connection therefore can't move it.
"""

import ipaddress
import logging
import socket
import time
from collections.abc import Callable
from dataclasses import dataclass
from http import HTTPStatus

import httpx

from sources import SourceError

logger = logging.getLogger(__name__)

MAX_FETCH_BYTES = 50 * 1024 * 1024  # decompressed; the content is untrusted
FETCH_DEADLINE_SECONDS = 120  # for one attempt, redirects included
CONNECT_TIMEOUT_SECONDS = 10
READ_TIMEOUT_SECONDS = 30
MAX_REDIRECTS = 5
FETCH_ATTEMPTS = 3
RETRY_BACKOFF_SECONDS = 2  # doubled after each attempt

UNREACHABLE = "The source page could not be reached."

# IPv6 ranges that carry an IPv4 address inside, which could be a private one.
_WRAPPING_NETWORKS = (
    ipaddress.ip_network("::ffff:0:0/96"),  # IPv4-mapped
    ipaddress.ip_network("64:ff9b::/96"),  # NAT64
    ipaddress.ip_network("64:ff9b:1::/48"),  # NAT64, local use
    ipaddress.ip_network("2002::/16"),  # 6to4
)

type Resolver = Callable[[str, int], list[str]]


class _RetryableError(Exception):
    """The attempt failed in a way that may pass, such as a timeout or a 5xx answer."""


@dataclass(frozen=True)
class FetchedPage:
    """A fetched page: its address after redirects, its content and its declared type."""

    url: str
    content: bytes
    mime_type: str | None


def is_public_address(address: str) -> bool:
    """Tell whether an IP address is an ordinary public one, safe to connect to."""
    try:
        ip = ipaddress.ip_address(address)
    except ValueError:
        return False
    if isinstance(ip, ipaddress.IPv6Address) and (
        ip.scope_id is not None or any(ip in network for network in _WRAPPING_NETWORKS)
    ):
        return False
    return ip.is_global and not (ip.is_multicast or ip.is_reserved)


def resolve_host(host: str, port: int) -> list[str]:
    """Return every address the system resolver gives for a host.

    Raises:
        OSError: If the name doesn't resolve.
    """
    answers = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    return list(dict.fromkeys(str(answer[4][0]) for answer in answers))


class PageFetcher:
    """Fetches pages over http and https, refusing private addresses."""

    def __init__(
        self,
        *,
        resolve: Resolver = resolve_host,
        transport: httpx.BaseTransport | None = None,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        """Build a fetcher; the arguments replace the network and the clock in tests."""
        self._resolve = resolve
        self._transport = transport
        self._sleep = sleep

    def fetch(self, url: str) -> FetchedPage:
        """Fetch a page, following redirects and retrying failures that may pass.

        Args:
            url: The http or https address.

        Returns:
            The page, decompressed.

        Raises:
            SourceError: If the address isn't http or https, leads to a private
                address, answers with an error, or is too large or too slow.
        """
        for attempt in range(FETCH_ATTEMPTS):
            if attempt:
                self._sleep(RETRY_BACKOFF_SECONDS * 2 ** (attempt - 1))
            try:
                return self._attempt(url)
            except (_RetryableError, httpx.RequestError, OSError) as e:
                logger.warning("Fetching a source page failed: %s", type(e).__name__)
        raise SourceError(UNREACHABLE)

    def _attempt(self, url: str) -> FetchedPage:
        deadline = time.monotonic() + FETCH_DEADLINE_SECONDS
        timeout = httpx.Timeout(READ_TIMEOUT_SECONDS, connect=CONNECT_TIMEOUT_SECONDS)
        # trust_env is off because a proxy from the environment would resolve hosts itself.
        with httpx.Client(transport=self._transport, timeout=timeout, trust_env=False) as client:
            current = _parse(url)
            for _ in range(MAX_REDIRECTS + 1):
                response = client.send(self._pinned_request(client, current), stream=True)
                try:
                    if response.has_redirect_location:
                        current = _parse(str(current.join(response.headers["Location"])))
                        continue
                    _check_status(response)
                    return FetchedPage(
                        url=str(current),
                        content=_read_body(response, deadline),
                        mime_type=_mime_type(response),
                    )
                finally:
                    response.close()
        raise SourceError("The source page redirects too many times.")

    def _pinned_request(self, client: httpx.Client, url: httpx.URL) -> httpx.Request:
        """Build a request to the checked address that still names the original host."""
        host = url.raw_host.decode("ascii")
        try:
            addresses = self._resolve(host, url.port or (443 if url.scheme == "https" else 80))
        except UnicodeError as e:
            raise SourceError(UNREACHABLE) from e
        if not addresses:
            raise _RetryableError
        if not all(map(is_public_address, addresses)):
            raise SourceError("The source page leads to a private address, so it wasn't fetched.")
        return client.build_request(
            "GET",
            url.copy_with(host=addresses[0]),
            headers={"Host": url.netloc.decode("ascii"), "User-Agent": "Fumbo"},
            extensions={"sni_hostname": host},
        )


def _parse(url: str) -> httpx.URL:
    try:
        parsed = httpx.URL(url)
    except httpx.InvalidURL as e:
        raise SourceError("The source page's address isn't a valid http or https address.") from e
    if parsed.scheme not in ("http", "https") or not parsed.host:
        raise SourceError("Only http and https addresses can be fetched.")
    return parsed


def _check_status(response: httpx.Response) -> None:
    if response.is_server_error:
        raise _RetryableError
    if not response.is_success:
        code = response.status_code
        phrase = f" ({HTTPStatus(code).phrase})" if code in HTTPStatus else ""
        raise SourceError(f"{UNREACHABLE} The site answered {code}{phrase}.")


def _read_body(response: httpx.Response, deadline: float) -> bytes:
    body = bytearray()
    for chunk in response.iter_bytes():
        body += chunk
        if len(body) > MAX_FETCH_BYTES:
            raise SourceError(
                f"The source page is too large; the limit is {MAX_FETCH_BYTES // 1024**2} MB."
            )
        if time.monotonic() > deadline:
            raise _RetryableError
    return bytes(body)


def _mime_type(response: httpx.Response) -> str | None:
    declared = response.headers.get("Content-Type", "").partition(";")[0].strip().lower()
    return declared or None
