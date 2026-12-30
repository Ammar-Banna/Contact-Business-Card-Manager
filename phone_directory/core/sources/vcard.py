"""vCard files (.vcf): the format phones and mail apps export contacts in."""

from __future__ import annotations

import quopri
import re
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from phone_directory.core.columns import CONTACT_COLUMNS
from phone_directory.core.sources.base import RawTable, check_row_count, read_text

MAX_LINE_LENGTH = 8192  # longer lines are photos
_FOLDED = re.compile(r"\r?\n[ \t]")
_PROPERTY = re.compile(r'((?:[^":]|"[^"]*")*):(.*)', re.DOTALL)
_ESCAPE = re.compile(r"\\(.)")
_SEPARATOR = re.compile(r"(?<!\\);")
_MOBILE_TYPES = {"CELL", "MOBILE", "IPHONE"}


@dataclass
class _Property:
    """One line of a card, such as ``TEL;TYPE=CELL:+966...``."""

    name: str
    params: dict[str, set[str]]
    raw: str

    @classmethod
    def parse(cls, line: str) -> _Property | None:
        match = _PROPERTY.fullmatch(line)
        if not match:
            return None
        name, *raw_params = match[1].split(";")
        params: dict[str, set[str]] = {}
        for param in raw_params:
            key, sep, value = param.upper().partition("=")
            if not sep:  # vCard 2.1 allows bare types such as "TEL;CELL:"
                key, value = "TYPE", key
            # A parameter can be repeated: "TYPE=CELL;TYPE=PREF" or 'TYPE="cell,pref"'.
            params.setdefault(key, set()).update(value.strip('"').split(","))
        return cls(name.rpartition(".")[2].upper(), params, match[2])

    def parts(self) -> list[str]:
        """The value split at its semicolons, decoded and without escapes."""
        text = self.raw
        if "QUOTED-PRINTABLE" in self.params.get("ENCODING", ()):
            data = quopri.decodestring(text.encode("ascii", "ignore"))
            charset = next(iter(self.params.get("CHARSET", ())), "UTF-8")
            try:
                text = data.decode(charset, "replace")
            except LookupError:
                text = data.decode("utf-8", "replace")
        return [
            _ESCAPE.sub(lambda m: " " if m[1] in "nN" else m[1], part).strip()
            for part in _SEPARATOR.split(text)
        ]

    @property
    def text(self) -> str:
        return ";".join(self.parts()).strip()


def _lines(text: str) -> Iterator[str]:
    """Lines with their continuations joined."""
    pending = ""
    for line in _FOLDED.sub("", text).splitlines():
        line, pending = pending + line, ""
        # Long quoted-printable text, such as any Arabic name, goes on after a final "=".
        if line.endswith("=") and "QUOTED-PRINTABLE" in line.partition(":")[0].upper():
            pending = line[:-1]
        elif len(line) <= MAX_LINE_LENGTH:
            yield line


def _contact(properties: list[_Property]) -> dict[str, str]:
    contact: dict[str, str] = {}
    name = other_phone = ""
    for prop in properties:
        text = prop.text
        if not text:
            continue
        if prop.name == "FN":
            contact.setdefault("Name", text)
        elif prop.name == "N":
            family, given, middle, *_ = [*prop.parts(), "", "", ""]
            name = name or " ".join(filter(None, (given, middle, family)))
        elif prop.name == "EMAIL":
            contact.setdefault("Email", text)
        elif prop.name == "TEL":
            phone = text[4:] if text.lower().startswith("tel:") else text
            if prop.params.get("TYPE", set()) & _MOBILE_TYPES:
                contact.setdefault("Phone", phone)
            other_phone = other_phone or phone
        elif prop.name == "ORG":
            organisation, department, *_ = [*prop.parts(), ""]
            contact.setdefault("Department", department or organisation)
    contact.setdefault("Name", name)
    contact.setdefault("Phone", other_phone)
    return contact


def read(path: Path) -> RawTable:
    contacts: list[dict[str, str]] = []
    card: list[_Property] | None = None
    for line in _lines(read_text(path)):
        marker = line.strip().upper()
        if marker == "BEGIN:VCARD":
            card = []
        elif card is None:
            continue
        elif marker == "END:VCARD":
            contacts.append(_contact(card))
            check_row_count(path, len(contacts))
            card = None
        elif prop := _Property.parse(line):
            card.append(prop)
    return RawTable(pd.DataFrame(contacts, columns=list(CONTACT_COLUMNS)))
