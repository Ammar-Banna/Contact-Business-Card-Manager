"""Searching contacts: forgiving about Arabic spelling, accents, word order and typos."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from difflib import get_close_matches

import pandas as pd

from phone_directory.core.text import digits_only, fold

#: A query must have at least this many digits to also search phone numbers,
#: so a 4-digit extension search does not match random mobile numbers.
MIN_PHONE_QUERY_DIGITS = 6

#: Typo tolerance, used only when nothing matches exactly. Shorter words have too many
#: near neighbours; the cutoff keeps different names such as Ahmad/Mohammad apart.
MIN_FUZZY_LENGTH = 4
FUZZY_CUTOFF = 0.78
MAX_FUZZY_WORDS = 50_000


@dataclass
class SearchResult:
    rows: pd.DataFrame
    similar: bool = False  # True when these are near matches, not exact ones


class SearchIndex:
    """Comparison keys for one contacts table, computed once instead of per keystroke."""

    def __init__(self, df: pd.DataFrame):
        self.df = df
        self._names = [fold(name) for name in df["Name"]]
        others = (map(fold, df[column]) for column in ("Number", "Email", "Department"))
        self._text = ["\n".join(fields) for fields in zip(self._names, *others, strict=True)]
        # Without leading zeros, so that 0549... and 00966549... both match +966549...
        self._phones = [digits_only(phone).lstrip("0") for phone in df["Phone"]]
        self._words: list[str] | None = None

    def search(self, term: str) -> SearchResult:
        """Contacts whose name, extension, e-mail or department contain every word of *term*.

        A term with enough digits also matches phone numbers however they are written. When
        nothing matches, names that are spelled almost the same are returned instead.
        """
        tokens = fold(term).split()
        if not tokens:
            return SearchResult(self.df)

        matches = [self._containing(token) for token in tokens]
        found = _all(matches) | self._with_phone(digits_only(term))
        if found.any():
            return SearchResult(self.df[found.to_numpy()])

        for position, token in enumerate(tokens):
            matches[position] |= self._with_similar_word(token)
        rows = self.df[_all(matches).to_numpy()]
        return SearchResult(rows, similar=len(rows) > 0)

    def _containing(self, token: str) -> pd.Series:
        return _mask(token in text for text in self._text)

    def _with_phone(self, digits: str) -> pd.Series:
        if len(digits) < MIN_PHONE_QUERY_DIGITS:
            return _mask(False for _ in self._phones)
        query = digits.lstrip("0")
        return _mask(
            # The second case: the full number was typed, but a local one is stored.
            bool(query) and (query in phone or (len(phone) >= 8 and query.endswith(phone)))
            for phone in self._phones
        )

    def _with_similar_word(self, token: str) -> pd.Series:
        words = self._similar_words(token)
        return _mask(not words.isdisjoint(name.split()) for name in self._names)

    def _similar_words(self, token: str) -> set[str]:
        if len(token) < MIN_FUZZY_LENGTH or not token.isalpha():
            return set()
        if self._words is None:
            self._words = sorted({word for name in self._names for word in name.split()})
        if len(self._words) > MAX_FUZZY_WORDS:
            return set()
        return set(get_close_matches(token, self._words, n=8, cutoff=FUZZY_CUTOFF))


def _mask(values: Iterable[bool]) -> pd.Series:
    return pd.Series(list(values), dtype=bool)


def _all(masks: list[pd.Series]) -> pd.Series:
    return pd.concat(masks, axis=1).all(axis=1)
