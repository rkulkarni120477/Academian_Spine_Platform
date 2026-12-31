"""Turn fetched source bodies into plain text, as the reference library does.

Only text/plain and text/html are accepted. HTML is reduced to visible text, with script,
style, noscript and template content removed. Bodies over MAX_SOURCE_BYTES are refused.
"""

from __future__ import annotations

from html.parser import HTMLParser

from spine_platform.crawl.guard import FetchResult

MAX_SOURCE_BYTES = 1_000_000
TEXT_CONTENT_TYPES = ("text/plain", "text/html")


class SourceTextError(ValueError):
    """Safe to show the caller."""


class _TextExtractor(HTMLParser):
    _SKIP = frozenset({"script", "style", "noscript", "template"})

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._skip_depth = 0
        self.chunks: list[str] = []

    def handle_starttag(self, tag, attrs):  # noqa: ARG002
        if tag in self._SKIP:
            self._skip_depth += 1

    def handle_endtag(self, tag):
        if tag in self._SKIP and self._skip_depth:
            self._skip_depth -= 1

    def handle_data(self, data):
        if not self._skip_depth:
            self.chunks.append(data)


def html_to_text(markup: str) -> str:
    extractor = _TextExtractor()
    extractor.feed(markup)
    extractor.close()
    lines = (" ".join(chunk.split()) for chunk in "".join(extractor.chunks).splitlines())
    return "\n".join(line for line in lines if line)


def text_from_fetch(result: FetchResult) -> str:
    if result.status_code >= 400:
        raise SourceTextError("source returned an error status")
    if result.content_type not in TEXT_CONTENT_TYPES:
        raise SourceTextError("source is not a text or HTML page")
    if len(result.body) > MAX_SOURCE_BYTES:
        raise SourceTextError("source is larger than the allowed size")
    text = result.body.decode("utf-8", errors="replace")
    return html_to_text(text) if result.content_type == "text/html" else text


def fetch_public_text(url: str) -> str:
    """Fetch one HTTPS URL through the SSRF guard and return its plain text."""
    from spine_platform.crawl.guard import fetch_public_https

    return text_from_fetch(fetch_public_https(url))
