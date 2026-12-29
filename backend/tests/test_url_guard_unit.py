"""Unit tests for the SSRF-safe URL guard. No real network access: resolvers and transports are fakes."""

from __future__ import annotations

import httpx
import pytest

from app.core.url_guard import (
    FetchError,
    UnsafeUrlError,
    fetch_text,
    html_to_text,
    validate_public_url,
)


def _resolver(*addresses: str):  # type: ignore[no-untyped-def]
    return lambda host: list(addresses)


PUBLIC = _resolver("93.184.216.34")  # a globally routable address


@pytest.mark.parametrize(
    "address",
    [
        "127.0.0.1",
        "10.0.0.5",
        "192.168.1.10",
        "172.16.4.4",
        "169.254.169.254",  # cloud metadata endpoint
        "100.64.0.1",  # carrier-grade NAT
        "0.0.0.0",  # noqa: S104 - testing that the unspecified address is refused
        "224.0.0.1",
        "::1",
        "fe80::1",
        "fc00::1",
        "::ffff:127.0.0.1",  # IPv4-mapped loopback
    ],
)
def test_non_public_addresses_are_refused(address: str) -> None:
    with pytest.raises(UnsafeUrlError):
        validate_public_url("https://example.com/page", resolver=_resolver(address))


def test_one_private_address_among_public_ones_is_refused() -> None:
    mixed = _resolver("93.184.216.34", "10.1.2.3")
    with pytest.raises(UnsafeUrlError):
        validate_public_url("https://example.com/", resolver=mixed)


@pytest.mark.parametrize(
    "url",
    [
        "file:///etc/passwd",
        "ftp://example.com/x",
        "gopher://example.com/",
        "javascript:alert(1)",
    ],
)
def test_non_http_schemes_are_refused(url: str) -> None:
    with pytest.raises(UnsafeUrlError):
        validate_public_url(url, resolver=PUBLIC)


def test_embedded_credentials_are_refused() -> None:
    with pytest.raises(UnsafeUrlError):
        validate_public_url("https://user:secret@example.com/", resolver=PUBLIC)


@pytest.mark.parametrize("url", ["https://example.com:8443/", "http://example.com:22/"])
def test_non_default_ports_are_refused(url: str) -> None:
    with pytest.raises(UnsafeUrlError):
        validate_public_url(url, resolver=PUBLIC)


def test_default_ports_and_public_address_are_accepted() -> None:
    assert validate_public_url("https://example.com:443/a", resolver=PUBLIC).host == "example.com"
    assert validate_public_url("http://example.com/", resolver=PUBLIC).addresses == (
        "93.184.216.34",
    )


def test_unresolvable_host_is_refused() -> None:
    def failing(_host: str) -> list[str]:
        raise OSError("no such host")

    with pytest.raises(UnsafeUrlError):
        validate_public_url("https://nope.invalid/", resolver=failing)


def test_redirect_to_private_address_is_refused() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.host == "public.example":
            return httpx.Response(302, headers={"location": "http://10.0.0.9/admin"})
        raise AssertionError("private address must never be requested")

    def resolver(host: str) -> list[str]:
        return ["93.184.216.34"] if host == "public.example" else ["10.0.0.9"]

    transport = httpx.MockTransport(handler)
    with pytest.raises(UnsafeUrlError):
        fetch_text("https://public.example/start", resolver=resolver, transport=transport)


def test_redirect_chain_is_capped() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(302, headers={"location": f"{request.url}x"})

    with pytest.raises(FetchError):
        fetch_text("https://loop.example/", resolver=PUBLIC, transport=httpx.MockTransport(handler))


def test_binary_content_type_is_refused() -> None:
    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, headers={"content-type": "application/pdf"}, content=b"%PDF")

    with pytest.raises(FetchError):
        fetch_text(
            "https://example.com/file", resolver=PUBLIC, transport=httpx.MockTransport(handler)
        )


def test_oversized_response_is_refused() -> None:
    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, headers={"content-type": "text/plain"}, content=b"a" * 1_000_001)

    with pytest.raises(FetchError):
        fetch_text(
            "https://example.com/big", resolver=PUBLIC, transport=httpx.MockTransport(handler)
        )


def test_html_is_reduced_to_visible_text() -> None:
    markup = "<html><head><style>p{}</style><script>evil()</script></head><body><h1>Title</h1><p>Body &amp; more</p></body></html>"
    text = html_to_text(markup)
    assert "Title" in text
    assert "Body & more" in text
    assert "evil" not in text
    assert "p{}" not in text


def test_text_page_is_returned_as_is_and_html_is_extracted() -> None:
    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200, headers={"content-type": "text/html; charset=utf-8"}, content=b"<p>Hello</p>"
        )

    assert (
        fetch_text("https://example.com/", resolver=PUBLIC, transport=httpx.MockTransport(handler))
        == "Hello"
    )
