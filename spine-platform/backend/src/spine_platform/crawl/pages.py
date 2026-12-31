"""Page reading for source crawls: one guarded fetch per URL, plus linked standards documents.

Every fetch is injected as ``fetch``. The default in the service layer is
``app.core.url_guard.fetch_text``, the shared SSRF guard (decision 5). Nothing here opens
a socket.

Ported from the reference ``read_page`` and its link helpers. Not ported: the Crawl4AI
browser and crawler Lambda paths, Wayback and blocked-host fallbacks, and HTML link
discovery. ``fetch_text`` returns plain text, so anchor hrefs are not visible here.
"""

from __future__ import annotations

import html
import re
from collections.abc import Callable
from urllib.parse import urljoin, urlparse

from spine_platform.crawl.guard import UnsafeTargetError as UnsafeUrlError
from spine_platform.sources.pipeline import prefer_blueprint, strip_navigation
from spine_platform.sources.text import SourceTextError as FetchError

TextFetch = Callable[[str], str]

# Cap for one crawled page including its linked documents. The URL guard already caps
# each response at 1 MB of bytes.
READ_MAX_CHARS = 500_000
# Landing-page text kept ahead of its linked documents.
LANDING_CAP = 50_000
# Whole linked documents are read up to this total size.
DOC_MAX_CHARS = 400_000
MAX_LINKED_DOCS = 5
MIN_ROOM_CHARS = 500

STANDARDS_LINK_RE = re.compile(
    r"(?i)blueprint|standard|competenc|framework"
    r"|learning objective|performance indicator|course outline"
)
MD_LINK = re.compile(r"\[([^\]]{1,200})\]\((https?:[^)\s]+)\)")
ATTACHMENT_URL_RE = re.compile(
    r"(?i)(?:\.(?:pdf|rtf)(?:\.aspx)?(?:$|[?&#])|getattachment"
    r"|(?:open_file|file|download|filename)=[^&#]*\.(?:pdf|rtf))"
)


def is_attachment_url(url: str) -> bool:
    """True for a downloadable standards document (PDF or RTF), not an HTML page."""
    return ATTACHMENT_URL_RE.search(url) is not None


def usable_doc_url(url: str) -> bool:
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        return False
    return not any(token in url for token in ("'", '"', " ", "<", ">"))


def clean_url(url: str, base_url: str) -> str:
    cleaned = urljoin(base_url, re.sub(r"^(https?:)/{2,}", r"\1//", html.unescape(url.strip())))
    return cleaned if usable_doc_url(cleaned) else ""


def markdown_standard_links(page_text: str, base_url: str) -> list[tuple[str, str]]:
    found: list[tuple[str, str]] = []
    seen: set[str] = set()
    for label, href in MD_LINK.findall(page_text):
        clean_label = re.sub(r"\s+", " ", label).strip()
        if not STANDARDS_LINK_RE.search(clean_label):
            continue
        url = clean_url(href, base_url)
        if url and url not in seen:
            seen.add(url)
            found.append((clean_label[:120], url))
    return found


def sibling_page(doc_url: str, page_url: str, label: str) -> bool:
    """A link to another page of the same site's catalog, not a document of this one."""
    doc, page = urlparse(doc_url), urlparse(page_url)
    if re.search(r"(?i)\.(pdf|docx?|xlsx?|pptx?)$", doc.path):
        return False
    if len(label) > 80:
        return True
    if doc.netloc.lower() != page.netloc.lower():
        return False
    doc_parent = doc.path.rstrip("/").rsplit("/", 1)[0]
    page_parent = page.path.rstrip("/").rsplit("/", 1)[0]
    return doc_parent == page_parent and doc.path.rstrip("/") != page.path.rstrip("/")


def with_linked_documents(
    url: str,
    page_text: str,
    *,
    fetch: TextFetch,
    link_source: str | None = None,
    focus: str = "",
) -> str:
    """Append standards documents linked from the landing page, pathway matches first."""
    seen: set[str] = set()
    links: list[tuple[str, str]] = []
    for label, doc_url in markdown_standard_links(link_source or page_text, url):
        if doc_url in seen or sibling_page(doc_url, url, label):
            continue
        seen.add(doc_url)
        links.append((label, doc_url))
    links = prefer_blueprint(links, focus, limit=MAX_LINKED_DOCS)
    if not links:
        return page_text

    parts = [page_text[:LANDING_CAP]]
    used = len(parts[0])
    page = url.rstrip("/")
    for label, doc_url in links:
        if doc_url.rstrip("/") == page:
            continue
        try:
            doc_text = fetch(doc_url).strip()
        except (FetchError, UnsafeUrlError):
            continue
        if not doc_text:
            continue
        section = f"\n\n--- Linked document: {label} ---\n{doc_text}"
        room = DOC_MAX_CHARS - used
        if room < MIN_ROOM_CHARS:
            break
        parts.append(section[:room])
        used += len(parts[-1])
    return "".join(parts) if len(parts) > 1 else page_text


def read_page(url: str, *, fetch: TextFetch, focus: str = "") -> str:
    """Readable text for one URL. Raises FetchError or UnsafeUrlError; the caller records them."""
    raw = fetch(url).strip()
    if not raw:
        raise FetchError("source returned no text")
    if is_attachment_url(url):
        return raw[:READ_MAX_CHARS]
    text = strip_navigation(raw) or raw
    text = with_linked_documents(url, text, fetch=fetch, link_source=raw, focus=focus)
    return text[:READ_MAX_CHARS]
