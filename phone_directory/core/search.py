"""Searching contacts: forgiving about Arabic spelling, accents, word order and typos."""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from difflib import get_close_matches

import pandas as pd

from phone_directory.utils.helpers import digits_only

#: A query must have at least this many digits to also search phone numbers,
#: so a 4-digit extension search does not match random mobile numbers.
MIN_PHONE_QUERY_DIGITS = 6

#: Typo tolerance, used only when nothing matches exactly. Shorter words have too many
#: near neighbours; the cutoff keeps different names such as Ahmad/Mohammad apart.
MIN_FUZZY_LENGTH = 4
FUZZY_CUTOFF = 0.78
MAX_FUZZY_WORDS = 50_000

_LETTERS = str.maketrans(
    {
        "ٱ": "ا",
        "ى": "ي",
        "ی": "ي",
        "ک": "ك",
        "ة": "ه",
        "ـ": None,  # tatweel
        **{ord(d): str(i) for i, d in enumerate("٠١٢٣٤٥٦٧٨٩")},
        **{ord(d): str(i) for i, d in enumerate("۰۱۲۳۴۵۶۷۸۹")},
    }
)
_ABD_RE = re.compile(r"\bعبد\s+(?=ال)")


def fold(text: str) -> str:
    """Reduce *text* to the form used for comparing.

    Case, accents, Arabic vowel marks and hamza forms are ignored, taa marbuta equals haa,
    Arabic digits equal Latin ones and "عبد الله" equals "عبدالله".
    """
    if text.isascii():
        return text.casefold()
    decomposed = unicodedata.normalize("NFKD", text.casefold())
    bare = "".join(c for c in decomposed if not unicodedata.combining(c)).translate(_LETTERS)
    return _ABD_RE.sub("عبد", bare)


@dataclass
class SearchResult:
    rows: pd.DataFrame
    similar: bool = False  # True when these are near matches, not exact ones


class SearchIndex:
    """Comparison keys for one contacts table, computed once instead of per keystroke."""

    def __init__(self, df: pd.DataFrame):
        self.df = df
        self._names = df["Name"].map(fold).astype(object)
        self._text = (
            self._names + "\n" + df["Number"].map(fold) + "\n" + df["Email"].map(fold)
        ).astype(object)
        self._phones = df["Phone"].map(lambda p: digits_only(fold(p))).astype(object)
        self._words: list[str] | None = None

    def _contains(self, token: str) -> pd.Series:
        return pd.Series([token in text for text in self._text], index=self.df.index, dtype=bool)

    def _similar_words(self, token: str) -> set[str]:
        if len(token) < MIN_FUZZY_LENGTH or not token.isalpha():
            return set()
        if self._words is None:
            self._words = sorted({w for name in self._names for w in name.split()})
        if len(self._words) > MAX_FUZZY_WORDS:
            return set()
        return set(get_close_matches(token, self._words, n=8, cutoff=FUZZY_CUTOFF))

    def search(self, term: str) -> SearchResult:
        """Contacts whose name, extension or e-mail contains every word of *term*.

        A term with enough digits also matches phone numbers whatever their spacing. When
        nothing matches, names that are spelled almost the same are returned instead.
        """
        tokens = fold(term).split()
        if not tokens:
            return SearchResult(self.df)

        masks = [self._contains(token) for token in tokens]
        found = pd.concat(masks, axis=1).all(axis=1)
        digits = digits_only("".join(tokens))
        if len(digits) >= MIN_PHONE_QUERY_DIGITS:
            found |= pd.Series([digits in p for p in self._phones], index=self.df.index, dtype=bool)
        if found.any():
            return SearchResult(self.df[found])

        for position, token in enumerate(tokens):
            words = self._similar_words(token)
            if words:
                near = [not words.isdisjoint(name.split()) for name in self._names]
                masks[position] |= pd.Series(near, index=self.df.index, dtype=bool)
        near_rows = self.df[pd.concat(masks, axis=1).all(axis=1)]
        return SearchResult(near_rows, similar=len(near_rows) > 0)
