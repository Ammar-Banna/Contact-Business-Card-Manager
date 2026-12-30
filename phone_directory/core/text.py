"""Cleaning and comparing text that comes from contact files."""

from __future__ import annotations

import math
import re
import unicodedata
from typing import Any

#: Longer values are cut, so a hostile or broken file cannot flood the interface.
MAX_FIELD_LENGTH = 256

_LINE_BREAKS = re.compile(r"[\t\r\n]+")

#: Characters that are never shown but change how text looks, compares or is stored.
_INVISIBLE = re.compile(
    "["
    "\x00-\x08\x0b-\x1f\x7f-\x9f"  # control characters
    "\u200b\u2060\ufeff"  # zero-width spaces (the joiners U+200C/D are kept: Persian, emoji)
    "\u061c\u200e\u200f\u202a-\u202e\u2066-\u2069"  # text direction, can disguise a name
    "\ud800-\udfff\ufffe\uffff"  # not characters at all; Excel files cannot hold them
    "]"
)


def clean_value(value: Any) -> str:
    """Convert a cell to safe display text.

    * Empty cells (``None``/``NaN``) become ``""`` and whole floats lose their ``.0``.
    * Line breaks become spaces and invisible characters are removed.
    * The text is stripped and cut to ``MAX_FIELD_LENGTH``.
    """
    if value is None:
        return ""
    if isinstance(value, float):
        if math.isnan(value):
            return ""
        if value.is_integer():
            value = int(value)
    text = _LINE_BREAKS.sub(" ", str(value))
    return _INVISIBLE.sub("", text).strip()[:MAX_FIELD_LENGTH]


# --------------------------------------------------------------- comparing
_EASTERN_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "0123456789" * 2)
_ARABIC_LETTERS = str.maketrans(
    {"ٱ": "ا", "ى": "ي", "ی": "ي", "ک": "ك", "ة": "ه", "ـ": None}  # the last one is tatweel
)
_ABD = re.compile(r"\bعبد\s+(?=ال)")


def fold(text: str) -> str:
    """Reduce *text* to the form used for comparing.

    Case, accents, Arabic vowel marks and hamza forms are ignored, taa marbuta equals haa,
    Arabic digits equal Latin ones and "عبد الله" equals "عبدالله".
    """
    if text.isascii():
        return text.casefold()
    decomposed = unicodedata.normalize("NFKD", text.casefold())
    bare = "".join(c for c in decomposed if not unicodedata.combining(c))
    return _ABD.sub("عبد", bare.translate(_ARABIC_LETTERS).translate(_EASTERN_DIGITS))


# ------------------------------------------------------------------ e-mail
#: Deliberately strict: no quotes, spaces, ``?``/``&``/``#`` (which would add mail headers
#: to a ``mailto:`` link), angle brackets or control characters.
_EMAIL = re.compile(r"[^@\s?&#/\\<>\"',;:%]+@[^@\s?&#/\\<>\"',;:%]+\.[^@\s?&#/\\<>\"',;:%]{2,}")


def is_valid_email(text: str) -> bool:
    """True for a plain ``name@domain.tld`` address that is safe to put in a ``mailto:`` link."""
    return _EMAIL.fullmatch(text) is not None


# ------------------------------------------------------------------- phone
_NON_DIGITS = re.compile(r"\D")

#: Enough final digits to recognise one phone number written with and without its country code.
_LOCAL_DIGITS = 9


def digits_only(text: str) -> str:
    """The digits of *text* in Latin form: ``"+966 54 918"`` and ``"٩٦٦ ٥٤"`` alike."""
    return _NON_DIGITS.sub("", text).translate(_EASTERN_DIGITS)


def phone_key(phone: str) -> str:
    """The same key for ``0549182736``, ``+966 54 918 2736`` and ``00966549182736``."""
    return digits_only(phone).lstrip("0")[-_LOCAL_DIGITS:]


def whatsapp_number(phone: str, country_code: str = "") -> str | None:
    """*phone* in the international form WhatsApp needs, or ``None`` if that is impossible.

    ``0549182736`` is a local number: it only works after its zero is replaced by
    *country_code*. So is ``549182736``, because Excel drops the zero of a numeric cell.
    """
    digits = digits_only(phone)
    if phone.lstrip().startswith("+"):
        return digits or None
    if digits.startswith("00"):
        return digits[2:] or None
    if digits.startswith("0") or 0 < len(digits) <= _LOCAL_DIGITS:
        return country_code + digits.lstrip("0") if country_code else None
    return digits or None
