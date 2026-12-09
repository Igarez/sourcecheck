"""Reading sources (text, HTML, PDF) from disk or from the web into a :class:`Document`."""

from __future__ import annotations

import hashlib
import json
import re
import urllib.request
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path

from . import __version__
from .document import Document

TEXT_SUFFIXES = {".txt", ".md", ".text", ".csv"}
HTML_SUFFIXES = {".html", ".htm", ".xhtml"}
PDF_SUFFIXES = {".pdf"}
KNOWN_SUFFIXES = TEXT_SUFFIXES | HTML_SUFFIXES | PDF_SUFFIXES

_BLOCK_TAGS = {
    "address", "article", "aside", "blockquote", "br", "dd", "div", "dl", "dt", "figcaption",
    "footer", "h1", "h2", "h3", "h4", "h5", "h6", "header", "hr", "li", "main", "nav", "ol",
    "p", "pre", "section", "table", "td", "th", "tr", "ul",
}  # fmt: skip
_SKIP_TAGS = {"script", "style", "noscript", "template", "svg", "title"}
_CHARSET = re.compile(rb"""<meta[^>]+charset=["']?([\w-]+)""", re.I)


class SourceError(Exception):
    """A source could not be found, fetched or read."""


class _TextExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.chunks: list[str] = []
        self._skip = 0

    def handle_starttag(self, tag, attrs):
        if tag in _SKIP_TAGS:
            self._skip += 1
        elif tag in _BLOCK_TAGS:
            self.chunks.append("\n")

    def handle_startendtag(self, tag, attrs):
        if tag in _BLOCK_TAGS:
            self.chunks.append("\n")

    def handle_endtag(self, tag):
        if tag in _SKIP_TAGS:
            self._skip = max(0, self._skip - 1)
        elif tag in _BLOCK_TAGS:
            self.chunks.append("\n")

    def handle_data(self, data):
        if not self._skip:
            self.chunks.append(data)


def html_to_text(html: str) -> str:
    """Visible text of an HTML page, one block element per line."""
    parser = _TextExtractor()
    parser.feed(html)
    parser.close()
    return "".join(parser.chunks)


def decode(data: bytes, charset: str | None = None) -> str:
    """Decode bytes using the declared charset, then UTF-8, then Windows-1252."""
    for enc in filter(None, [charset, "utf-8-sig", "cp1252"]):
        try:
            return data.decode(enc)
        except (LookupError, UnicodeDecodeError):
            continue
    return data.decode("utf-8", errors="replace")


def pdf_segments(path: Path) -> list[tuple[str, str]]:
    """One segment per line of text, labelled with its page number."""
    try:
        from pypdf import PdfReader
    except ImportError as exc:  # pragma: no cover - depends on the environment
        raise SourceError(
            f"{path.name} is a PDF; install PDF support with: pip install 'sourcecheck[pdf]'"
        ) from exc
    segments = []
    for page_no, page in enumerate(PdfReader(str(path)).pages, 1):
        for line in (page.extract_text() or "").splitlines():
            segments.append((line, f"page {page_no}"))
    return segments


def load_document(path: Path, *, kind: str | None = None, **opts: bool) -> Document:
    """Read a local file into a :class:`Document`. ``kind`` overrides the file extension."""
    if not path.is_file():
        raise SourceError(f"source file not found: {path}")
    kind = kind or _kind_from_suffix(path.suffix.lower())
    if kind == "pdf":
        return Document.from_segments(pdf_segments(path), **opts)
    data = path.read_bytes()
    if kind == "html":
        m = _CHARSET.search(data[:4096])
        text = html_to_text(decode(data, m.group(1).decode() if m else None))
    else:
        text = decode(data)
    return Document.from_text(text, **opts)


def _kind_from_suffix(suffix: str) -> str:
    if suffix in PDF_SUFFIXES:
        return "pdf"
    if suffix in HTML_SUFFIXES:
        return "html"
    return "text"


def _kind_from_content_type(content_type: str) -> str:
    ct = content_type.lower()
    if "pdf" in ct:
        return "pdf"
    if "html" in ct or "xml" in ct:
        return "html"
    return "text"


def fetch(url: str, cache_dir: Path, *, refresh: bool = False, timeout: float = 30) -> Path:
    """Download ``url`` once into ``cache_dir`` and return the local copy.

    Next to the copy, a ``.json`` file records when it was fetched and its SHA-256, so the exact
    bytes a quote was checked against can be shown later.
    """
    key = hashlib.sha1(url.encode("utf-8")).hexdigest()[:16]
    cache_dir.mkdir(parents=True, exist_ok=True)
    meta_path = cache_dir / f"{key}.json"
    if meta_path.is_file() and not refresh:
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        body = cache_dir / meta["file"]
        if body.is_file():
            return body
    req = urllib.request.Request(url, headers={"User-Agent": f"sourcecheck/{__version__}"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = resp.read()
            content_type = resp.headers.get("Content-Type", "")
    except Exception as exc:
        raise SourceError(f"could not fetch {url}: {exc}") from exc
    suffix = {"pdf": ".pdf", "html": ".html", "text": ".txt"}[_kind_from_content_type(content_type)]
    body = cache_dir / f"{key}{suffix}"
    body.write_bytes(data)
    meta = {
        "url": url,
        "file": body.name,
        "fetched_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "sha256": hashlib.sha256(data).hexdigest(),
        "content_type": content_type,
    }
    meta_path.write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
    return body
