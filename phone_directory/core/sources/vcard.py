"""vCard files (.vcf): the format phones and mail apps export contacts in."""

from __future__ import annotations

import quopri
import re
from pathlib import Path

import pandas as pd

from phone_directory.core.directory import DirectoryError
from phone_directory.core.sources.base import MAX_ROWS, read_text
from phone_directory.i18n import tr

MAX_LINE_LENGTH = 8192
_FOLDED_RE = re.compile(r"\r?\n[ \t]")
_MOBILE_TYPES = {"CELL", "MOBILE", "IPHONE"}


def _unescape(value: str) -> str:
    return (
        value.replace("\\n", " ")
        .replace("\\N", " ")
        .replace("\\,", ",")
        .replace("\\;", ";")
        .replace("\\\\", "\\")
    )


def _split_line(line: str) -> tuple[str, dict[str, str], str] | None:
    """Split ``NAME;PARAM=x:value`` into ``(name, params, value)``."""
    head, sep, value = line.partition(":")
    if not sep:
        return None
    name, *raw_params = head.split(";")
    params: dict[str, str] = {}
    for raw in raw_params:
        key, _, val = raw.partition("=")
        # vCard 2.1 allows bare parameters such as ``TEL;CELL:``.
        params[(key if val else "TYPE").upper()] = (val or key).upper()
    return name.split(".")[-1].upper(), params, value


def _decode(value: str, params: dict[str, str]) -> str:
    if params.get("ENCODING") == "QUOTED-PRINTABLE":
        charset = params.get("CHARSET", "UTF-8").lower()
        value = quopri.decodestring(value.encode("ascii", "ignore")).decode(charset, "replace")
    return _unescape(value)


def _parse_card(lines: list[str]) -> dict[str, str]:
    card: dict[str, str] = {}
    fallback_phone = ""
    for line in lines:
        parsed = _split_line(line)
        if not parsed:
            continue
        name, params, raw = parsed
        value = _decode(raw, params).strip()
        if not value:
            continue
        if name == "FN":
            card.setdefault("Name", value)
        elif name == "N":
            family, given, middle, *_ = [*value.split(";"), "", "", ""]
            card.setdefault("N", " ".join(p for p in (given, middle, family) if p.strip()))
        elif name == "EMAIL":
            card.setdefault("Email", value)
        elif name == "TEL":
            types = set(params.get("TYPE", "").replace(",", " ").split())
            if types & _MOBILE_TYPES:
                card.setdefault("Phone", value)
            else:
                fallback_phone = fallback_phone or value
        elif name == "ORG":
            org, _, department = value.partition(";")
            card.setdefault("Department", department.split(";")[0].strip() or org.strip())
    card.setdefault("Name", card.pop("N", ""))
    card.pop("N", None)
    if fallback_phone:
        card.setdefault("Phone", fallback_phone)
    return card


def read(path: Path) -> pd.DataFrame:
    text = _FOLDED_RE.sub("", read_text(path))
    cards: list[dict[str, str]] = []
    current: list[str] | None = None
    for line in text.splitlines():
        if len(line) > MAX_LINE_LENGTH:
            continue
        marker = line.strip().upper()
        if marker == "BEGIN:VCARD":
            current = []
        elif marker == "END:VCARD" and current is not None:
            cards.append(_parse_card(current))
            current = None
            if len(cards) > MAX_ROWS:
                raise DirectoryError(
                    tr("{file} has more than {limit:,} contacts.", file=path.name, limit=MAX_ROWS)
                )
        elif current is not None:
            current.append(line)
    return pd.DataFrame(cards)
