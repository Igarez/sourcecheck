"""Text normalization: decides what counts as "the same text".

Only differences that never change meaning are erased: Unicode compatibility forms, typographic
quotes and dashes, invisible characters, soft hyphens and runs of whitespace. Words, digits and
punctuation are kept, so "1.500" never matches "1,500" and "80%" never matches "8%".
"""

from __future__ import annotations

import re
import unicodedata

_TYPOGRAPHIC = str.maketrans(
    {
        "‘": "'",
        "’": "'",
        "‚": "'",
        "‛": "'",
        "′": "'",
        "‹": "'",
        "›": "'",
        "“": '"',
        "”": '"',
        "„": '"',
        "‟": '"',
        "«": '"',
        "»": '"',
        "‐": "-",
        "‑": "-",
        "‒": "-",
        "–": "-",
        "—": "-",
        "―": "-",
        "−": "-",
    }
)
_INVISIBLE = re.compile("[­​‌‍⁠﻿]")
_WHITESPACE = re.compile(r"\s+")
# An elision inside a quote: "...", "[...]" or "(...)" (the single-character ellipsis becomes
# "..." under NFKC before this runs).
_ELISION = re.compile(r"\s*[\[(]?\.\.\.[\])]?\s*")


def normalize(text: str, *, ignore_case: bool = False, ignore_accents: bool = False) -> str:
    """Return ``text`` in the canonical form used for every comparison."""
    t = unicodedata.normalize("NFKC", text)
    t = _INVISIBLE.sub("", t)
    t = t.translate(_TYPOGRAPHIC)
    if ignore_accents:
        t = "".join(c for c in unicodedata.normalize("NFD", t) if not unicodedata.combining(c))
        t = unicodedata.normalize("NFC", t)
    if ignore_case:
        t = t.casefold()
    return _WHITESPACE.sub(" ", t).strip()


def split_elisions(normalized_quote: str) -> list[str]:
    """Split a normalized quote on its elisions; each fragment must appear in order."""
    parts = [p.strip() for p in _ELISION.split(normalized_quote)]
    return [p for p in parts if p]
