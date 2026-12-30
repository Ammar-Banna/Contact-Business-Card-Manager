"""Building the directory: validating contact tables and merging them into one."""

from __future__ import annotations

from typing import NamedTuple

import pandas as pd

from phone_directory.core.columns import CONTACT_COLUMNS, map_columns
from phone_directory.core.text import fold, phone_key
from phone_directory.i18n import tr


class DirectoryError(Exception):
    """A problem with a contact source, described in words the user can read."""


def empty_directory() -> pd.DataFrame:
    return pd.DataFrame(columns=[*CONTACT_COLUMNS, "Source"], dtype=object)


def normalize(df: pd.DataFrame) -> pd.DataFrame:
    """Validate and clean a raw contacts table.

    Headers are matched flexibly (see :mod:`phone_directory.core.columns`), a missing name
    falls back to the e-mail, phone or extension, and rows with nothing in them are dropped.
    The result always has all of ``CONTACT_COLUMNS``.
    """
    mapped = map_columns(df)
    if "Name" not in mapped:
        raise DirectoryError(tr("Missing required column(s): {columns}", columns="Name"))

    out = mapped.reindex(columns=list(CONTACT_COLUMNS), fill_value="").astype(object)
    for fallback in ("Email", "Phone", "Number"):
        out["Name"] = out["Name"].where(out["Name"] != "", out[fallback])
    return out[(out != "").any(axis=1)].reset_index(drop=True)


# ------------------------------------------------------- recognising a person
class _Person(NamedTuple):
    words: list[str]  # of the name; none if the contact has no name of its own
    phone: str

    def is_same_as(self, other: _Person) -> bool:
        """Same name, or compatible names without contradicting phone numbers."""
        if self.words == other.words:
            return True
        phones_agree = not self.phone or not other.phone or self.phone == other.phone
        return phones_agree and self._name_fits(other)

    def _name_fits(self, other: _Person) -> bool:
        """True for "Ali H." and "Ali Omar Hassan": the shorter name fits in the longer."""
        shorter, longer = sorted((self.words, other.words), key=len)
        return all(any(b.startswith(a) or a.startswith(b) for b in longer) for a in shorter)


def _number_people(emails: pd.Series, names: pd.Series, phones: pd.Series) -> list[int]:
    """Tell apart the people who share one e-mail address, such as ``info@company.com``.

    Returns 0 for the first person seen with an address, 1 for the second, and so on.
    """
    seen: dict[str, list[_Person]] = {}
    numbers = []
    for email, name, phone in zip(emails, names, phones, strict=True):
        # A contact without a name is called by its e-mail, which does not say who it is.
        words = [] if name == fold(email) else name.replace(".", " ").split()
        person, people = _Person(words, phone), seen.setdefault(email, [])
        matches = (n for n, other in enumerate(people) if person.is_same_as(other))
        number = next(matches, len(people))
        if number == len(people):
            people.append(person)
        numbers.append(number)
    return numbers


def _person_key(df: pd.DataFrame) -> pd.Series:
    """Identify the same person across sources, or ``""`` when there is nothing to go on.

    Preference: e-mail and name, then name and phone, then name and extension.
    """
    email = df["Email"].str.casefold()
    name = df["Name"].map(fold)
    phone = df["Phone"].map(phone_key)
    number = df["Number"]

    key = ("n|" + name + "|" + number).where(number != "", "")
    key = ("p|" + name + "|" + phone).where(phone != "", key)
    key = ("e|" + email).where(email != "", key)

    shared = (email != "") & email.duplicated(keep=False)
    if shared.any():
        people = _number_people(email[shared], name[shared], phone[shared])
        key[shared] += [f"|{person}" for person in people]
    return key


# ------------------------------------------------------------------- merging
def _join_sources(names: pd.Series) -> str:
    return ", ".join(dict.fromkeys(name for name in names if isinstance(name, str)))


def merge_contacts(frames: list[pd.DataFrame]) -> pd.DataFrame:
    """Combine normalised tables from several sources into one table sorted by name.

    The same person found in more than one source becomes one row: the first source wins,
    and its blanks are filled from the later ones.
    """
    frames = [frame for frame in frames if len(frame)]
    if not frames:
        return empty_directory()
    df = pd.concat(frames, ignore_index=True)
    if "Source" not in df:
        df["Source"] = ""
    df["_order"] = range(len(df))
    df["_key"] = _person_key(df)

    recognised = df["_key"] != ""
    merged = (
        df[recognised]
        .replace({"": pd.NA})  # "first" skips missing values
        .groupby("_key", sort=False)
        .agg(dict.fromkeys(CONTACT_COLUMNS, "first") | {"Source": _join_sources, "_order": "min"})
    )
    out = pd.concat([merged, df[~recognised].drop(columns="_key")]).fillna("")
    out = out.sort_values("_order").drop(columns="_order")
    out = out.iloc[out["Name"].str.casefold().argsort(kind="stable")]
    return out.reset_index(drop=True)


def contact_at(df: pd.DataFrame, index: int) -> dict[str, str]:
    """The contact stored at row label *index* as a plain dict."""
    return {key: str(value) for key, value in df.loc[index].items()}
