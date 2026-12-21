"""Cleaning, merging and searching contacts. This module has no Qt dependency."""

from __future__ import annotations

import math
import re
from typing import Any

import pandas as pd

from phone_directory.utils.helpers import digits_only

#: The fields of a contact, in display order.
CONTACT_COLUMNS: tuple[str, ...] = ("Name", "Number", "Email", "Phone", "Department")

#: Columns a source must provide. Everything else may be empty.
REQUIRED_COLUMNS: tuple[str, ...] = ("Name",)

#: Longer values are cut, so a hostile or broken file cannot flood the interface.
MAX_FIELD_LENGTH = 256

#: A phone query must have at least this many digits to also search phone numbers,
#: so a 4-digit extension search does not match random mobile numbers.
MIN_PHONE_QUERY_DIGITS = 6


class DirectoryError(Exception):
    """Raised when a contact source cannot be used."""


# ----------------------------------------------------------------- cleaning
_WHITESPACE_RE = re.compile(r"[\t\r\n]+")
# C0/C1 controls plus the bidi embedding/override characters (U+202A-U+202E), which
# can make a name display differently from how it is stored.
_CONTROL_RE = re.compile(r"[\x00-\x08\x0b-\x1f\x7f-\x9f\u202a-\u202e]")


def clean_value(value: Any) -> str:
    """Convert a cell to safe display text.

    * Empty cells (``NaN``/``None``) become ``""``.
    * Whole floats such as ``1234.0`` become ``"1234"``.
    * Line breaks become spaces, control characters are removed, and the text is
      stripped and cut to ``MAX_FIELD_LENGTH``.
    """
    if value is None or value is pd.NA:
        return ""
    if isinstance(value, float):
        if math.isnan(value):
            return ""
        if value.is_integer():
            return str(int(value))
    text = _WHITESPACE_RE.sub(" ", str(value))
    return _CONTROL_RE.sub("", text).strip()[:MAX_FIELD_LENGTH]


# ------------------------------------------------------------ column naming
def _header_key(header: Any) -> str:
    """Lower-case a header and drop punctuation: ``"E-mail 1 - Value"`` -> ``"email1value"``."""
    return re.sub(r"[^0-9a-z\u0600-\u06ff]", "", str(header).casefold())


_ALIASES: dict[str, tuple[str, ...]] = {
    "Name": ("name", "full name", "display name", "fn", "contact name", "الاسم", "الاسم الكامل"),
    "Number": (
        "number",
        "extension",
        "ext",
        "internal number",
        "التحويلة",
        "رقم التحويلة",
        "الرقم الداخلي",
    ),
    "Email": (
        "email",
        "e-mail",
        "email address",
        "e-mail address",
        "mail",
        "e-mail 1 - value",
        "البريد",
        "البريد الإلكتروني",
    ),
    "Phone": (
        "phone",
        "mobile",
        "mobile phone",
        "mobile number",
        "cell",
        "cell phone",
        "tel",
        "phone 1 - value",
        "primary phone",
        "الجوال",
        "رقم الجوال",
        "الهاتف",
    ),
    "Department": (
        "department",
        "dept",
        "organization",
        "organization name",
        "organisation",
        "company",
        "org",
        "القسم",
        "الإدارة",
        "الجهة",
    ),
}
_LOOKUP = {_header_key(a): canon for canon, aliases in _ALIASES.items() for a in aliases}
_NAME_PARTS = {
    "first": {"firstname", "givenname"},
    "middle": {"middlename", "additionalname"},
    "last": {"lastname", "familyname", "surname"},
}


def map_columns(df: pd.DataFrame) -> pd.DataFrame:
    """Rename recognised headers (any case, Arabic or English) to the contact columns.

    Unknown columns are dropped. A name given as separate first/last columns, as in
    Google or Outlook exports, is joined into ``Name``.
    """
    columns: dict[str, Any] = {}
    parts: dict[str, Any] = {}
    for header in df.columns:
        key = _header_key(header)
        canonical = _LOOKUP.get(key)
        if canonical:
            columns.setdefault(canonical, header)
            continue
        for part, keys in _NAME_PARTS.items():
            if key in keys:
                parts.setdefault(part, header)

    out = pd.DataFrame({canon: df[header] for canon, header in columns.items()})
    if "Name" not in out and parts:
        pieces = [df[parts[p]] for p in ("first", "middle", "last") if p in parts]
        out["Name"] = [
            " ".join(filter(None, (clean_value(v) for v in row)))
            for row in zip(*pieces, strict=True)
        ]
    return out


def normalize(df: pd.DataFrame) -> pd.DataFrame:
    """Validate and clean a raw contacts table.

    Headers are matched flexibly (see :func:`map_columns`), every cell becomes clean
    text, a missing name falls back to the e-mail, phone or extension, and rows with
    nothing in them are dropped. The result always has all of ``CONTACT_COLUMNS``.
    """
    mapped = map_columns(df)
    missing = [col for col in REQUIRED_COLUMNS if col not in mapped.columns]
    if missing:
        raise DirectoryError(f"Missing required column(s): {', '.join(missing)}")

    for col in CONTACT_COLUMNS:
        if col not in mapped.columns:
            mapped[col] = ""
    out = mapped[list(CONTACT_COLUMNS)].astype(object).apply(lambda column: column.map(clean_value))

    for fallback in ("Email", "Phone", "Number"):
        out["Name"] = out["Name"].where(out["Name"] != "", out[fallback])
    out = out[(out != "").any(axis=1)]
    return out.reset_index(drop=True)


# ------------------------------------------------------------------ merging
def _dedupe_key(df: pd.DataFrame) -> pd.Series:
    """Identify the same person across sources, or ``""`` when there is nothing to go on.

    Preference: e-mail, then name + phone digits, then name + extension. Two different
    people who share an extension (and have different e-mails) are never merged.
    """
    email = df["Email"].str.casefold()
    name = df["Name"].str.casefold()
    phone = df["Phone"].map(digits_only)
    number = df["Number"]

    key = ("e|" + email).where(email != "", "")
    by_phone = ("p|" + name + "|" + phone).where((name != "") & (phone != ""), "")
    by_number = ("n|" + name + "|" + number).where((name != "") & (number != ""), "")
    key = key.where(key != "", by_phone)
    return key.where(key != "", by_number)


def merge_contacts(frames: list[pd.DataFrame]) -> pd.DataFrame:
    """Combine normalised tables from several sources into one sorted table.

    The same person found in more than one source is merged into one row: the first
    source wins, and its blanks are filled from the later ones. The result is sorted by
    name.
    """
    frames = [f for f in frames if len(f)]
    if not frames:
        return pd.DataFrame(columns=list(CONTACT_COLUMNS) + ["Source"])
    df = pd.concat(frames, ignore_index=True)
    if "Source" not in df:
        df["Source"] = ""
    df["_order"] = range(len(df))
    df["_key"] = _dedupe_key(df)

    keyed = df[df["_key"] != ""].replace({"": pd.NA})
    agg: dict[str, Any] = {col: "first" for col in df.columns if col not in ("_key", "_order")}
    agg["Source"] = lambda s: ", ".join(dict.fromkeys(v for v in s if isinstance(v, str) and v))
    agg["_order"] = "min"
    merged = keyed.groupby("_key", sort=False).agg(agg)

    out = pd.concat([merged, df[df["_key"] == ""]], ignore_index=True)
    out = out.drop(columns="_key").fillna("")
    out = out.sort_values(["_order"]).drop(columns="_order")
    out = out.iloc[out["Name"].str.casefold().argsort(kind="stable")]
    return out.reset_index(drop=True)


# ---------------------------------------------------------------- searching
def filter_contacts(df: pd.DataFrame, term: str) -> pd.DataFrame:
    """Return the rows matching *term* (case-insensitive) in name, extension or e-mail.

    A term with at least ``MIN_PHONE_QUERY_DIGITS`` digits also matches mobile numbers,
    whatever their spacing, e.g. ``"549182"`` finds ``"+966 54 918 2736"``.
    """
    term = term.strip().casefold()
    if not term:
        return df
    mask = df["Name"].str.casefold().str.contains(term, regex=False)
    mask |= df["Number"].str.contains(term, regex=False)
    mask |= df["Email"].str.casefold().str.contains(term, regex=False)
    digits = digits_only(term)
    if len(digits) >= MIN_PHONE_QUERY_DIGITS:
        mask |= df["Phone"].map(digits_only).str.contains(digits, regex=False)
    return df[mask]


def contact_at(df: pd.DataFrame, index: int) -> dict[str, str]:
    """Return the contact stored at row label *index* as a plain dict."""
    return {key: str(value) for key, value in df.loc[index].items()}
