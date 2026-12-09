"""A source document as one normalized string that still knows where each part came from."""

from __future__ import annotations

import re
from bisect import bisect_right
from dataclasses import dataclass, field

from .normalize import normalize

# A line that ends in "letter-" followed by a line that starts in lowercase was hyphenated by the
# layout ("trabaja-" / "dores"), not by the author.
_HYPHENATED = re.compile(r"\w-$")


@dataclass
class Document:
    """Normalized text of a source plus the location label (page, line) of every segment."""

    text: str = ""
    starts: list[int] = field(default_factory=list)
    labels: list[str] = field(default_factory=list)

    @classmethod
    def from_segments(
        cls,
        segments: list[tuple[str, str]],
        *,
        ignore_case: bool = False,
        ignore_accents: bool = False,
    ) -> Document:
        """Build a document from ``(text, location_label)`` pairs, usually one per line."""
        doc = cls()
        parts: list[str] = []
        length = 0
        for raw, label in segments:
            seg = normalize(raw, ignore_case=ignore_case, ignore_accents=ignore_accents)
            if not seg:
                continue
            if parts and _HYPHENATED.search(parts[-1]) and seg[0].islower():
                parts[-1] = parts[-1][:-1]
                length -= 1
                start = length
            else:
                if parts:
                    parts.append(" ")
                    length += 1
                start = length
            doc.starts.append(start)
            doc.labels.append(label)
            parts.append(seg)
            length += len(seg)
        doc.text = "".join(parts)
        return doc

    @classmethod
    def from_text(cls, text: str, **opts: bool) -> Document:
        """Build a document from plain text; locations are reported as line numbers."""
        lines = text.splitlines()
        return cls.from_segments([(line, f"line {i}") for i, line in enumerate(lines, 1)], **opts)

    def locate(self, offset: int) -> str:
        """The location label of the segment that contains ``offset``."""
        if not self.starts:
            return ""
        i = bisect_right(self.starts, offset) - 1
        return self.labels[max(i, 0)]
