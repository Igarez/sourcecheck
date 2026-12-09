"""Finding a quote in a document, and the closest passage when it is not there."""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass
from difflib import SequenceMatcher

from .document import Document
from .normalize import normalize, split_elisions

_WORD = re.compile(r"\S+")
_SENTENCE_END = re.compile(r"(?<=[.!?;])\s+")
_PUNCTUATION = "\"'.,;:!?()[]{}<>"


@dataclass
class Found:
    start: int
    end: int
    location: str


@dataclass
class Closest:
    text: str
    similarity: float  # matched_words / quote_words
    location: str
    matched_words: int = 0
    quote_words: int = 0


def word_key(word: str) -> str:
    """A word without the punctuation around it, for word-by-word comparison."""
    return word.strip(_PUNCTUATION)


def compare_words(quote_words: list[str], passage_words: list[str]) -> SequenceMatcher:
    """A word-level matcher between a quote and a passage that ignores surrounding punctuation."""
    return SequenceMatcher(
        None,
        [word_key(w) for w in quote_words],
        [word_key(w) for w in passage_words],
        autojunk=False,
    )


def _at_boundary(text: str, start: int, end: int) -> bool:
    """True if ``text[start:end]`` does not cut a word in half at either edge."""
    left_ok = start == 0 or not (text[start - 1].isalnum() and text[start].isalnum())
    right_ok = end == len(text) or not (text[end - 1].isalnum() and text[end].isalnum())
    return left_ok and right_ok


def _find_whole(text: str, fragment: str, pos: int) -> int:
    i = text.find(fragment, pos)
    while i >= 0 and not _at_boundary(text, i, i + len(fragment)):
        i = text.find(fragment, i + 1)
    return i


def find_quote(
    quote: str, doc: Document, *, ignore_case: bool = False, ignore_accents: bool = False
) -> Found | None:
    """Locate ``quote`` verbatim (after normalization) in ``doc``.

    Elisions ("...", "[...]", "(...)") split the quote into fragments that must all appear, in
    order. Fragments never match inside a word: "80%" is not found in "180%".
    """
    fragments = split_elisions(
        normalize(quote, ignore_case=ignore_case, ignore_accents=ignore_accents)
    )
    if not fragments:
        return None
    pos, first = 0, None
    for fragment in fragments:
        i = _find_whole(doc.text, fragment, pos)
        if i < 0:
            return None
        if first is None:
            first = i
        pos = i + len(fragment)
    return Found(first, pos, doc.locate(first))


def _sentences(doc: Document) -> list[tuple[int, int]]:
    """Start and end offsets of every sentence of ``doc``.

    A sentence ends at terminal punctuation, and also where a new line of the source starts with
    a capital letter (headings and list items rarely end in a period).
    """
    text = doc.text
    cuts = {(m.start(), m.end()) for m in _SENTENCE_END.finditer(text)}
    for start in doc.starts[1:]:
        if text[start : start + 1].isupper() and text[start - 1 : start] == " ":
            cuts.add((start - 1, start))
    spans, pos = [], 0
    for cut_start, cut_end in sorted(cuts):
        if cut_start > pos:
            spans.append((pos, cut_start))
        pos = max(pos, cut_end)
    if pos < len(text):
        spans.append((pos, len(text)))
    return spans


def _candidates(doc: Document, n_words: int) -> list[tuple[int, int]]:
    """Passages worth comparing: runs of one to three sentences, and windows inside long ones."""
    text = doc.text
    sentences = _sentences(doc)
    longest = 3 * n_words + 10
    out = []
    for i, (start, _) in enumerate(sentences):
        for k in range(3):
            if i + k >= len(sentences):
                break
            end = sentences[i + k][1]
            words = list(_WORD.finditer(text, start, end))
            if len(words) <= longest:
                out.append((start, end))
                continue
            if k == 0:
                size, step = 2 * n_words, max(1, n_words // 2)
                for a in range(0, len(words) - n_words + 1, step):
                    b = min(len(words), a + size) - 1
                    out.append((words[a].start(), words[b].end()))
            break
    return out


def closest_passage(
    quote: str,
    doc: Document,
    *,
    ignore_case: bool = False,
    ignore_accents: bool = False,
    shortlist: int = 20,
) -> Closest | None:
    """The passage of ``doc`` that best explains ``quote``, and how much of the quote it holds.

    Passages are whole sentences (or runs of up to three), so the report shows what the source
    actually says. A cheap word-overlap pass keeps a shortlist; only those are compared
    character by character. ``similarity`` is the share of the quote's words found, in order,
    in the passage.
    """
    q = " ".join(
        split_elisions(normalize(quote, ignore_case=ignore_case, ignore_accents=ignore_accents))
    )
    q_words = q.split()
    if not q_words or not doc.text:
        return None
    want = Counter(q_words)

    scored = []
    for start, end in _candidates(doc, len(q_words)):
        have = Counter(doc.text[start:end].split())
        overlap = sum(min(have[w], c) for w, c in want.items())
        scored.append((overlap, -(end - start), start, end))
    scored.sort(reverse=True)

    matcher = SequenceMatcher(None, autojunk=False)
    matcher.set_seq2(q)
    best: tuple[float, float, int, int, int] | None = None
    for _, _, start, end in scored[:shortlist]:
        matcher.set_seq1(doc.text[start:end])
        blocks = [b for b in matcher.get_matching_blocks() if b.size]
        matched = sum(b.size for b in blocks)
        if not matched:
            continue
        recall, precision = matched / len(q), matched / (end - start)
        score = 5 * precision * recall / (4 * precision + recall)  # F2: coverage weighs more
        if best is None or score > best[0]:
            first = next((b.a for b in blocks if b.size >= 3), blocks[0].a)
            best = (score, recall, start, end, start + first)
    if best is None:
        return None
    _, _, start, end, first = best
    passage = doc.text[start:end]
    words = compare_words(q_words, passage.split())
    matched = sum(b.size for b in words.get_matching_blocks())
    return Closest(passage, matched / len(q_words), doc.locate(first), matched, len(q_words))
