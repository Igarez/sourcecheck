# Contributing

Issues and pull requests are welcome.

1. Open an issue first for anything bigger than a small fix, so we can agree on the approach.
2. Set up: `python -m venv .venv`, then `pip install -e ".[dev]"` inside it.
3. Every change comes with a test. Run `pytest`, `ruff check .` and `ruff format --check .`
   before opening the pull request; CI runs the same three on Linux and Windows.
4. One topic per pull request, with a short title in the imperative
   (`fix: keep line numbers after hyphenation`).

The matching rules are the core of the project: a change that makes more quotes pass needs a test
that shows the meaning of the quote cannot change.

By contributing you agree that your contribution is licensed under the Apache License 2.0.
