"""sourcecheck: deterministic citation checking for LLM-extracted data."""

__version__ = "0.1.0"

from .check import ClaimResult, Options, Problem, check_file, fingerprint, stamp_file  # noqa: E402
from .document import Document  # noqa: E402
from .match import closest_passage, find_quote  # noqa: E402
from .normalize import normalize  # noqa: E402

__all__ = [
    "ClaimResult",
    "Document",
    "Options",
    "Problem",
    "__version__",
    "check_file",
    "closest_passage",
    "find_quote",
    "fingerprint",
    "normalize",
    "stamp_file",
]
