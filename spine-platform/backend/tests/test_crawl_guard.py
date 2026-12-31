"""Phase E crawler SSRF guard. Synthetic resolvers and transports only: no network access."""

import httpx
import pytest

from spine_platform.crawl.guard import (
    MAX_BYTES,
    MAX_REDIRECTS,
    TooManyRedirectsError,
    UnsafeTargetError,
    fetch_public_https,
    validate_url,
)

PUBLIC = "93.184.216.34"
PUBLIC_V6 = "2606:2800:220:1:248:1893:25c8:1946"


def resolver_for(mapping):
    def resolve(host):
        if host not in mapping:
            raise AssertionError(f"unexpected lookup for {host}")
        return mapping[host]

    return resolve


PUBLIC_RESOLVER = resolver_for({"example.com": [PUBLIC]})


@pytest.mark.parametrize(
    "url",
    [
        "http://example.com/",
        "ftp://example.com/",
        "file:///etc/passwd",
        "https://user:pass@example.com/",
        "https://example.com:8443/",
        "https:///path-only",
    ],
)
def test_scheme_credentials_port_and_host_are_checked(url):
    with pytest.raises(UnsafeTargetError):
        validate_url(url, PUBLIC_RESOLVER)


def test_non_ascii_host_is_refused():
    with pytest.raises(UnsafeTargetError):
        validate_url("https://exämple.com/", resolver_for({"exämple.com": [PUBLIC]}))


@pytest.mark.parametrize(
    "address",
    [
        "127.0.0.1",
        "10.0.0.5",
        "172.16.9.1",
        "192.168.1.1",
        "169.254.169.254",
        "100.64.0.1",
        "0.0.0.0",
        "224.0.0.1",
        "::1",
        "fe80::1",
        "fd00::1",
        "::ffff:10.0.0.5",
    ],
)
def test_non_public_addresses_are_refused(address):
    with pytest.raises(UnsafeTargetError):
        validate_url("https://example.com/", resolver_for({"example.com": [address]}))


def test_one_private_answer_rejects_the_whole_host():
    mixed = resolver_for({"example.com": [PUBLIC, "10.1.2.3"]})
    with pytest.raises(UnsafeTargetError):
        validate_url("https://example.com/", mixed)


def test_unresolvable_host_is_refused():
    with pytest.raises(UnsafeTargetError):
        validate_url("https://example.com/", resolver_for({"example.com": []}))


def test_public_ipv4_and_ipv6_are_accepted_and_pinned():
    target = validate_url("https://example.com/a?b=1", resolver_for({"example.com": [PUBLIC]}))
    assert target.address == PUBLIC
    assert target.path_and_query == "/a?b=1"
    v6 = validate_url("https://example.com/", resolver_for({"example.com": [PUBLIC_V6]}))
    assert v6.address == PUBLIC_V6


def _client(handler):
    return httpx.Client(transport=httpx.MockTransport(handler), follow_redirects=False)


def test_fetch_connects_to_the_pinned_ip_with_host_and_sni():
    seen = {}

    def handler(request):
        seen["url"] = str(request.url)
        seen["host"] = request.headers["host"]
        seen["sni"] = request.extensions.get("sni_hostname")
        return httpx.Response(200, content=b"<html>ok</html>")

    result = fetch_public_https(
        "https://example.com/spec", resolver=PUBLIC_RESOLVER, client=_client(handler)
    )
    assert seen == {"url": f"https://{PUBLIC}/spec", "host": "example.com", "sni": "example.com"}
    assert result.status_code == 200
    assert result.body_bytes == len(b"<html>ok</html>")
    assert result.redirects == 0


def test_redirect_to_plain_http_is_refused():
    def handler(request):
        return httpx.Response(302, headers={"location": "http://example.com/plain"})

    with pytest.raises(UnsafeTargetError):
        fetch_public_https(
            "https://example.com/", resolver=PUBLIC_RESOLVER, client=_client(handler)
        )


def test_redirect_to_a_private_host_is_refused_on_the_second_hop():
    resolver = resolver_for({"example.com": [PUBLIC], "internal.example": ["10.0.0.7"]})
    calls = []

    def handler(request):
        calls.append(str(request.url))
        return httpx.Response(302, headers={"location": "https://internal.example/admin"})

    with pytest.raises(UnsafeTargetError):
        fetch_public_https("https://example.com/", resolver=resolver, client=_client(handler))
    assert calls == [f"https://{PUBLIC}/"]


def test_redirect_loop_is_bounded():
    def handler(request):
        return httpx.Response(301, headers={"location": "https://example.com/again"})

    with pytest.raises(TooManyRedirectsError):
        fetch_public_https(
            "https://example.com/", resolver=PUBLIC_RESOLVER, client=_client(handler)
        )


def test_redirect_count_is_recorded_on_success():
    hops = {"n": 0}

    def handler(request):
        hops["n"] += 1
        if hops["n"] <= 2:
            return httpx.Response(307, headers={"location": "/next"})
        return httpx.Response(200, content=b"done")

    result = fetch_public_https(
        "https://example.com/start", resolver=PUBLIC_RESOLVER, client=_client(handler)
    )
    assert result.redirects == 2
    assert result.final_url == "https://example.com/next"
    assert MAX_REDIRECTS >= result.redirects


def test_oversized_response_is_refused():
    chunk = b"x" * (MAX_BYTES + 1)

    def handler(request):
        return httpx.Response(200, content=chunk)

    with pytest.raises(UnsafeTargetError):
        fetch_public_https(
            "https://example.com/", resolver=PUBLIC_RESOLVER, client=_client(handler)
        )
