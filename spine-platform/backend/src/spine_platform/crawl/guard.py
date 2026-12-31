"""Validated, IP-pinned HTTPS fetches for the worker's crawler (SSRF guard).

Rules (see DECISIONS-LOG, Phase E):
- HTTPS only, default port 443, no userinfo, ASCII host names.
- Every resolved address must be globally routable. A single non-global answer rejects the URL.
- Redirects are not followed by the HTTP client. Each hop is validated again and the connection
  goes to a validated IP with the original host as Host header and TLS SNI.
- Response bodies are capped. Errors carry only the exception class name in queue records.
"""

from __future__ import annotations

import ipaddress
import socket
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from urllib.parse import urljoin, urlsplit

import httpx

MAX_REDIRECTS = 5
MAX_BYTES = 5 * 1024 * 1024
TIMEOUT_SECONDS = 15.0
ALLOWED_PORT = 443

Resolver = Callable[[str], Iterable[str]]


class UnsafeTargetError(ValueError):
    """The URL or one of its resolved addresses is not allowed for worker fetches."""


class TooManyRedirectsError(UnsafeTargetError):
    pass


@dataclass(frozen=True)
class PinnedTarget:
    url: str
    host: str
    path_and_query: str
    address: str


@dataclass(frozen=True)
class FetchResult:
    status_code: int
    final_url: str
    body_bytes: int
    redirects: int
    content_type: str = ""
    body: bytes = b""


def system_resolver(host: str) -> list[str]:
    infos = socket.getaddrinfo(host, ALLOWED_PORT, type=socket.SOCK_STREAM)
    return [str(info[4][0]) for info in infos]


def _public_address(raw: str) -> str:
    try:
        ip = ipaddress.ip_address(raw.split("%", 1)[0])
    except ValueError as exc:
        raise UnsafeTargetError("resolver returned a non-IP address") from exc
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
        ip = ip.ipv4_mapped
    if not ip.is_global or ip.is_multicast:
        raise UnsafeTargetError("target resolves to a non-public address")
    return str(ip)


def validate_url(url: str, resolver: Resolver = system_resolver) -> PinnedTarget:
    parts = urlsplit(url)
    if parts.scheme.lower() != "https":
        raise UnsafeTargetError("only https URLs may be fetched")
    if parts.username is not None or parts.password is not None:
        raise UnsafeTargetError("URLs with embedded credentials are refused")
    if parts.port not in (None, ALLOWED_PORT):
        raise UnsafeTargetError("only the default HTTPS port may be fetched")
    host = (parts.hostname or "").lower()
    if not host:
        raise UnsafeTargetError("URL has no host")
    try:
        host.encode("ascii")
    except UnicodeEncodeError as exc:
        raise UnsafeTargetError("non-ASCII host names are refused") from exc

    addresses = list(resolver(host))
    if not addresses:
        raise UnsafeTargetError("host did not resolve")
    checked = [_public_address(address) for address in addresses]
    path = parts.path or "/"
    if parts.query:
        path = f"{path}?{parts.query}"
    return PinnedTarget(url=url, host=host, path_and_query=path, address=checked[0])


def _pinned_url(target: PinnedTarget) -> str:
    literal = f"[{target.address}]" if ":" in target.address else target.address
    return f"https://{literal}{target.path_and_query}"


def fetch_public_https(
    url: str,
    *,
    resolver: Resolver = system_resolver,
    client: httpx.Client | None = None,
) -> FetchResult:
    owns_client = client is None
    http = client or httpx.Client(timeout=TIMEOUT_SECONDS, follow_redirects=False)
    try:
        current = url
        for hop in range(MAX_REDIRECTS + 1):
            target = validate_url(current, resolver)
            with http.stream(
                "GET",
                _pinned_url(target),
                headers={"Host": target.host},
                extensions={"sni_hostname": target.host},
            ) as response:
                if response.status_code in (301, 302, 303, 307, 308):
                    location = response.headers.get("location")
                    if not location:
                        raise UnsafeTargetError("redirect without a location")
                    current = urljoin(current, location)
                    continue
                buffer = bytearray()
                for chunk in response.iter_bytes():
                    buffer.extend(chunk)
                    if len(buffer) > MAX_BYTES:
                        raise UnsafeTargetError("response exceeds the size limit")
                return FetchResult(
                    status_code=response.status_code,
                    final_url=current,
                    body_bytes=len(buffer),
                    redirects=hop,
                    content_type=response.headers.get("content-type", "")
                    .split(";")[0]
                    .strip()
                    .lower(),
                    body=bytes(buffer),
                )
        raise TooManyRedirectsError("too many redirects")
    finally:
        if owns_client:
            http.close()
