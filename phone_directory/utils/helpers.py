"""Small, dependency-free helper functions."""

from __future__ import annotations

import re

_NON_DIGITS_RE = re.compile(r"\D")


def digits_only(text: str) -> str:
    """Strip everything except digits, e.g. ``"+966 54 918 2736"`` -> ``"966549182736"``."""
    return _NON_DIGITS_RE.sub("", text)
