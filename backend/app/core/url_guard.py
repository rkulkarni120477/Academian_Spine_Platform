"""SSRF-safe URL validation and fetching. Every user-supplied URL goes through here.

Rules, applied to the initial URL and to every redirect hop:

- Scheme must be http or https. No credentials in the URL.
- Port must be the default for the scheme (80 or 443).
- Every address the host resolves to must be globally routable. Loopback, private,
  link-local, multicast, reserved, and unspecified addresses are refused.
- Redirects are not followed automatically. Each Location is validated again.
- Responses are size-capped and only text content types are accepted.
"""

from __future__ import annotations

import ipaddress
import socket
from collections.abc import Callable
from dataclasses import dataclass
from html.parser import HTMLParser
from urllib.parse import urljoin, urlsplit

import httpx

MAX_REDIRECTS = 3
MAX_RESPONSE_BYTES = 1_000_000
REQUEST_TIMEOUT_SECONDS = 10.0
ALLOWED_SCHEMES = frozenset({"http", "https"})
DEFAULT_PORTS = {"http": 80, "https": 443}
TEXT_CONTENT_TYPES = ("text/plain", "text/html")

Resolver = Callable[[str], list[str]]


class UnsafeUrlError(ValueError):
    """Raised when a URL fails validation. The message is safe to show the caller."""


class FetchError(Exception):
    """Raised when a permitted URL cannot be fetched as text."""


@dataclass(frozen=True)
class ValidatedUrl:
    url: str
    host: str
    addresses: tuple[str, ...]


def _system_resolver(host: str) -> list[str]:
    infos = socket.getaddrinfo(host, None, proto=socket.IPPROTO_TCP)
    return sorted({str(info[4][0]) for info in infos})


def _is_public(address: str) -> bool:
    ip = ipaddress.ip_address(address)
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
        ip = ip.ipv4_mapped
    return ip.is_global and not (
        ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_multicast
        or ip.is_reserved
        or ip.is_unspecified
    )


def validate_public_url(url: str, *, resolver: Resolver = _system_resolver) -> ValidatedUrl:
    parts = urlsplit(url.strip())
    if parts.scheme.lower() not in ALLOWED_SCHEMES:
        raise UnsafeUrlError("only http and https URLs are allowed")
    if parts.username is not None or parts.password is not None:
        raise UnsafeUrlError("URLs with embedded credentials are not allowed")
    host = (parts.hostname or "").strip().lower()
    if not host:
        raise UnsafeUrlError("URL must include a host")
    try:
        port = parts.port
    except ValueError as exc:
        raise UnsafeUrlError("URL has an invalid port") from exc
    scheme = parts.scheme.lower()
    if port is not None and port != DEFAULT_PORTS[scheme]:
        raise UnsafeUrlError("only the default ports 80 and 443 are allowed")

    try:
        addresses = resolver(host)
    except OSError as exc:
        raise UnsafeUrlError("host could not be resolved") from exc
    if not addresses:
        raise UnsafeUrlError("host could not be resolved")
    for address in addresses:
        try:
            public = _is_public(address)
        except ValueError as exc:
            raise UnsafeUrlError("host resolved to an invalid address") from exc
        if not public:
            raise UnsafeUrlError("host resolves to a non-public address")
    return ValidatedUrl(url=url.strip(), host=host, addresses=tuple(addresses))


class _TextExtractor(HTMLParser):
    _SKIP = frozenset({"script", "style", "noscript", "template"})

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._skip_depth = 0
        self.chunks: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:  # noqa: ARG002
        if tag in self._SKIP:
            self._skip_depth += 1

    def handle_endtag(self, tag: str) -> None:
        if tag in self._SKIP and self._skip_depth:
            self._skip_depth -= 1

    def handle_data(self, data: str) -> None:
        if not self._skip_depth:
            self.chunks.append(data)


def html_to_text(markup: str) -> str:
    extractor = _TextExtractor()
    extractor.feed(markup)
    extractor.close()
    lines = (" ".join(chunk.split()) for chunk in "".join(extractor.chunks).splitlines())
    return "\n".join(line for line in lines if line)


def fetch_text(
    url: str,
    *,
    resolver: Resolver = _system_resolver,
    transport: httpx.BaseTransport | None = None,
) -> str:
    """Fetch a permitted URL as plain text, validating every redirect hop."""
    current = url
    with httpx.Client(
        follow_redirects=False,
        timeout=REQUEST_TIMEOUT_SECONDS,
        transport=transport,
        headers={"User-Agent": "AcademianSpinePlatform/0.1"},
    ) as client:
        for _ in range(MAX_REDIRECTS + 1):
            validate_public_url(current, resolver=resolver)
            try:
                with client.stream("GET", current) as response:
                    if response.is_redirect:
                        location = response.headers.get("location")
                        if not location:
                            raise FetchError("redirect without a location")
                        current = urljoin(current, location)
                        continue
                    if response.status_code >= 400:
                        raise FetchError("source returned an error status")
                    content_type = (
                        response.headers.get("content-type", "").split(";")[0].strip().lower()
                    )
                    if content_type not in TEXT_CONTENT_TYPES:
                        raise FetchError("source is not a text or HTML page")
                    body = bytearray()
                    for chunk in response.iter_bytes():
                        body.extend(chunk)
                        if len(body) > MAX_RESPONSE_BYTES:
                            raise FetchError("source is larger than the allowed size")
                    text = bytes(body).decode(response.encoding or "utf-8", errors="replace")
            except httpx.HTTPError as exc:
                raise FetchError("source could not be fetched") from exc
            return html_to_text(text) if content_type == "text/html" else text
    raise FetchError("too many redirects")
