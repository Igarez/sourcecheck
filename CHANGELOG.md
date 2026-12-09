# Changelog

## 0.1.0 — 2026-12-09

First release.

- Check 1: claims at the required confidence level have text, source, date and quote; dates are ISO.
- Check 2: the quote appears verbatim in its source (text, HTML or PDF), with elisions and
  layout hyphenation handled; when it does not, the closest passage, its location and its
  similarity are reported.
- Check 3: a fingerprint written by `sourcecheck stamp` detects claims edited after review.
- Sources from local files, a sources folder or a URL (`--fetch`), with a cache that records the
  fetch time and SHA-256 of every download.
- Text and JSON output; exit codes for CI.
