"""Small, dependency-free helper functions."""

from __future__ import annotations

import html
import re

_NON_DIGITS_RE = re.compile(r"\D")


def digits_only(text: str) -> str:
    """Strip everything except digits, e.g. ``"+966 54 918 2736"`` -> ``"966549182736"``."""
    return _NON_DIGITS_RE.sub("", text)


#: Deliberately strict: no quotes, spaces, ``?``/``&``/``#`` (which would add mail headers
#: to a ``mailto:`` link), angle brackets or control characters.
_EMAIL_RE = re.compile(
    r"^[^@\s?&#/\\<>\"',;:%]+@[^@\s?&#/\\<>\"',;:%]+\.[^@\s?&#/\\<>\"',;:%]{2,}$"
)


def is_valid_email(text: str) -> bool:
    """True for a plain ``name@domain.tld`` address that is safe to put in a ``mailto:`` link."""
    return _EMAIL_RE.match(text) is not None


def plain_tooltip(text: str) -> str:
    """Return *text* as a tooltip that Qt shows literally.

    Qt renders a tooltip as HTML when it looks like markup, so data from a contact file
    must be escaped and wrapped to be shown as written.
    """
    return f"<p>{html.escape(text)}</p>"
