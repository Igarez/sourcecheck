"""The three checks: the claim is complete, its quote is in its source, and it has not changed."""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import asdict, dataclass, field
from datetime import date
from pathlib import Path
from typing import Any

from .document import Document
from .match import Closest, closest_passage, find_quote
from .normalize import normalize
from .sources import KNOWN_SUFFIXES, SourceError, fetch, load_document

REQUIRED_FIELDS = ("text", "source", "date", "quote")
_DATE = re.compile(r"^\d{4}(-\d{2}(-\d{2})?)?$")


@dataclass
class Problem:
    code: str
    message: str


@dataclass
class ClaimResult:
    id: str
    status: str  # "pass", "fail" or "skip"
    problems: list[Problem] = field(default_factory=list)
    location: str | None = None
    stamped: bool = False
    closest: Closest | None = None
    quote: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class Options:
    require: frozenset[str] = frozenset({"verified"})
    sources_dir: Path | None = None
    fetch: bool = False
    refresh: bool = False
    cache_dir: Path = Path(".sourcecheck-cache")
    ignore_case: bool = False
    ignore_accents: bool = False


def fingerprint(claim: dict[str, Any]) -> str:
    """A short hash of what the claim says (its text, and its value if it has one)."""
    parts = [normalize(str(claim.get("text", "")))]
    if "value" in claim:
        parts.append(normalize(json.dumps(claim["value"], ensure_ascii=False, sort_keys=True)))
    return hashlib.sha256("\x1f".join(parts).encode("utf-8")).hexdigest()[:12]


def _valid_date(value: Any) -> bool:
    if not isinstance(value, str) or not _DATE.match(value):
        return False
    if len(value) == 10:
        try:
            date.fromisoformat(value)
        except ValueError:
            return False
    return True


def load_claims(path: Path) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Read a claims file: ``{"sources": {...}, "claims": [...]}`` or a bare list of claims."""
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    if isinstance(data, list):
        return data, {}
    if not isinstance(data, dict) or not isinstance(data.get("claims"), list):
        raise ValueError(f'{path}: expected a list of claims or an object with a "claims" list')
    sources = data.get("sources") or {}
    if not isinstance(sources, dict):
        raise ValueError(f'{path}: "sources" must be an object keyed by source id')
    return data["claims"], sources


class Checker:
    """Runs the checks for every claim of one claims file, reading each source only once."""

    def __init__(self, claims_path: Path, sources: dict[str, Any], options: Options) -> None:
        self.base = claims_path.parent
        self.sources = sources
        self.opts = options
        self._docs: dict[str, Document | SourceError] = {}

    def document(self, source_id: str) -> Document:
        if source_id not in self._docs:
            try:
                self._docs[source_id] = self._load(source_id)
            except SourceError as exc:
                self._docs[source_id] = exc
        doc = self._docs[source_id]
        if isinstance(doc, SourceError):
            raise doc
        return doc

    def _load(self, source_id: str) -> Document:
        opts = {"ignore_case": self.opts.ignore_case, "ignore_accents": self.opts.ignore_accents}
        entry = self.sources.get(source_id)
        if isinstance(entry, str):
            entry = {"path": entry}
        entry = entry or {}
        kind = entry.get("type")
        if entry.get("path"):
            path = (self.base / entry["path"]).resolve()
            if path.is_file() or not (entry.get("url") and self.opts.fetch):
                return load_document(path, kind=kind, **opts)
        if entry.get("url") and self.opts.fetch:
            local = fetch(entry["url"], self.opts.cache_dir, refresh=self.opts.refresh)
            return load_document(local, kind=kind, **opts)
        if self.opts.sources_dir:
            for suffix in sorted(KNOWN_SUFFIXES):
                candidate = self.opts.sources_dir / f"{source_id}{suffix}"
                if candidate.is_file():
                    return load_document(candidate, kind=kind, **opts)
        if entry.get("url"):
            raise SourceError(f"source '{source_id}' has only a URL; run with --fetch to read it")
        raise SourceError(f"source '{source_id}' has no file (add a path or use --sources)")

    def known(self, source_id: str) -> bool:
        if source_id in self.sources:
            return True
        if self.opts.sources_dir:
            return any(
                (self.opts.sources_dir / f"{source_id}{s}").is_file() for s in KNOWN_SUFFIXES
            )
        return False

    def check(self, claim: dict[str, Any]) -> ClaimResult:
        cid = str(claim.get("id") or "(no id)")
        result = ClaimResult(id=cid, status="pass", quote=claim.get("quote"))
        problems = result.problems
        required = claim.get("confidence") in self.opts.require

        if not claim.get("id"):
            problems.append(Problem("missing_id", "the claim has no id"))

        # 1. The claim is complete.
        if required:
            for name in REQUIRED_FIELDS:
                if not claim.get(name):
                    problems.append(Problem("missing_field", f"missing {name}"))
        if claim.get("date") and not _valid_date(claim["date"]):
            problems.append(
                Problem("bad_date", f"date {claim['date']!r} is not YYYY, YYYY-MM or YYYY-MM-DD")
            )
        source_id = claim.get("source")
        if claim.get("quote") and not source_id and not required:
            problems.append(Problem("missing_field", "missing source"))
        if source_id and not self.known(source_id):
            problems.append(Problem("unknown_source", f"source '{source_id}' is not declared"))

        # 2. The quote is in the source.
        quote = claim.get("quote")
        if quote and source_id and self.known(source_id):
            try:
                doc = self.document(source_id)
            except SourceError as exc:
                problems.append(Problem("source_error", str(exc)))
            else:
                norm = {
                    "ignore_case": self.opts.ignore_case,
                    "ignore_accents": self.opts.ignore_accents,
                }
                found = find_quote(quote, doc, **norm)
                if found:
                    result.location = found.location
                else:
                    problems.append(Problem("quote_not_found", "the quote is not in the source"))
                    result.closest = closest_passage(quote, doc, **norm)

        # 3. The claim has not changed since it was verified.
        if claim.get("fingerprint"):
            if claim["fingerprint"] == fingerprint(claim):
                result.stamped = True
            else:
                problems.append(
                    Problem(
                        "changed_since_verified",
                        "the claim changed after it was verified; review it and run stamp",
                    )
                )

        if problems:
            result.status = "fail"
        elif not quote and not required:
            result.status = "skip"
        return result


def check_file(path: Path, options: Options | None = None) -> list[ClaimResult]:
    """Check every claim of a claims file."""
    claims, sources = load_claims(path)
    checker = Checker(path, sources, options or Options())
    return [checker.check(c) for c in claims]


def stamp_file(path: Path, options: Options | None = None) -> tuple[int, list[ClaimResult]]:
    """Record the fingerprint of every claim whose fields and quote pass.

    Stamping is the explicit "I reviewed this" step, so a claim that only failed because it
    changed since its last stamp is stamped again.
    """
    raw = json.loads(path.read_text(encoding="utf-8-sig"))
    claims, sources = load_claims(path)
    checker = Checker(path, sources, options or Options())
    stamped = 0
    results = []
    for claim in claims:
        result = checker.check(claim)
        blocking = [p for p in result.problems if p.code != "changed_since_verified"]
        if result.status != "skip" and not blocking:
            new = fingerprint(claim)
            if claim.get("fingerprint") != new:
                claim["fingerprint"] = new
                stamped += 1
            result = checker.check(claim)
        results.append(result)
    if stamped:
        if isinstance(raw, dict):
            raw["claims"] = claims
        else:
            raw = claims
        path.write_text(json.dumps(raw, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return stamped, results
