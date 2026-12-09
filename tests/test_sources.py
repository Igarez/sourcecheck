import json

import pytest

from sourcecheck import sources
from sourcecheck.document import Document
from sourcecheck.match import find_quote
from sourcecheck.sources import SourceError, decode, fetch, html_to_text, load_document

from .conftest import make_pdf

HTML = """<html><head><title>Ignored title</title><style>p{color:red}</style>
<script>var claim = "1.500 trabajadores";</script></head>
<body><nav>Inicio</nav><p>La obra emplea a <b>más de 1.500</b> trabajadores.</p>
<p>Segundo párrafo.</p></body></html>"""


def test_html_keeps_visible_text_and_drops_scripts_and_styles():
    text = html_to_text(HTML)
    assert "más de 1.500 trabajadores" in " ".join(text.split())
    assert "var claim" not in text and "color:red" not in text and "Ignored title" not in text


def test_html_blocks_become_separate_lines():
    d = Document.from_text(html_to_text(HTML))
    assert d.locate(d.text.index("Segundo")) != d.locate(d.text.index("La obra"))


def test_html_file_declared_in_windows_1252_is_decoded(tmp_path):
    page = '<meta charset="windows-1252"><p>mano de obra rionegrina, 80% más</p>'
    path = tmp_path / "page.html"
    path.write_bytes(page.encode("cp1252"))
    assert find_quote("80% más", load_document(path))


def test_decode_falls_back_to_windows_1252():
    assert decode("más".encode("cp1252")) == "más"


def test_missing_file_is_a_source_error(tmp_path):
    with pytest.raises(SourceError):
        load_document(tmp_path / "nope.txt")


def test_pdf_lines_are_labelled_with_their_page(tmp_path):
    pytest.importorskip("pypdf")
    path = tmp_path / "doc.pdf"
    path.write_bytes(
        make_pdf([["Cover page"], ["The pipeline em-", "ploys 1,500 workers at the same time."]])
    )
    found = find_quote("The pipeline employs 1,500 workers", load_document(path))
    assert found is not None and found.location == "page 2"


class _FakeResponse:
    def __init__(self, body, content_type):
        self._body = body
        self.headers = {"Content-Type": content_type}

    def read(self):
        return self._body

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def test_fetch_downloads_once_and_records_a_hash(tmp_path, monkeypatch):
    calls = []

    def fake_urlopen(req, timeout):
        calls.append(req.full_url)
        return _FakeResponse(b"<p>hola</p>", "text/html; charset=utf-8")

    monkeypatch.setattr(sources.urllib.request, "urlopen", fake_urlopen)
    first = fetch("https://example.org/a", tmp_path)
    second = fetch("https://example.org/a", tmp_path)
    assert first == second and first.suffix == ".html"
    assert len(calls) == 1
    meta = json.loads(next(tmp_path.glob("*.json")).read_text(encoding="utf-8"))
    assert meta["url"] == "https://example.org/a" and len(meta["sha256"]) == 64


def test_fetch_failure_is_a_source_error(tmp_path, monkeypatch):
    def broken(req, timeout):
        raise OSError("network down")

    monkeypatch.setattr(sources.urllib.request, "urlopen", broken)
    with pytest.raises(SourceError, match="network down"):
        fetch("https://example.org/b", tmp_path)
