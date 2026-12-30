"""Forgiving search: Arabic spelling, accents, word order and typos."""

import pandas as pd
import pytest

from phone_directory.core.directory import normalize
from phone_directory.core.search import SearchIndex
from phone_directory.core.text import fold


@pytest.fixture(scope="module")
def index():
    names = [
        "أحمد الراشد",
        "محمد بن عبد الله",
        "فاطمة مصطفى",
        "Aaron James Smith",
        "José Núñez",
        "Mohammed Ali",
    ]
    df = normalize(pd.DataFrame({"Name": names, "Number": ["10", "20", "30", "8569", "50", "60"]}))
    return SearchIndex(df)


@pytest.mark.parametrize(
    ("term", "name"),
    [
        ("احمد", "أحمد الراشد"),  # hamza
        ("أحمَد", "أحمد الراشد"),  # vowel mark
        ("فاطمه", "فاطمة مصطفى"),  # taa marbuta
        ("مصطفي", "فاطمة مصطفى"),  # alef maqsura
        ("عبدالله", "محمد بن عبد الله"),  # joined compound name
        ("عبد الله", "محمد بن عبد الله"),
        ("٨٥٦٩", "Aaron James Smith"),  # Arabic digits
        ("smith aaron", "Aaron James Smith"),  # any word order
        ("jose nunez", "José Núñez"),
    ],
)
def test_spelling_variants_match_exactly(index, term, name):
    result = index.search(term)
    assert list(result.rows["Name"]) == [name]
    assert not result.similar


@pytest.mark.parametrize(
    ("term", "name"),
    [("smtih", "Aaron James Smith"), ("mohamed", "Mohammed Ali"), ("الرشد", "أحمد الراشد")],
)
def test_typos_find_similar_names_and_say_so(index, term, name):
    result = index.search(term)
    assert list(result.rows["Name"]) == [name]
    assert result.similar


@pytest.mark.parametrize("term", ["zzzzzz", "xy", "9999", "(", "smith zzzzzz"])
def test_no_far_fetched_suggestions(index, term):
    result = index.search(term)
    assert result.rows.empty
    assert not result.similar


def test_every_word_must_match(index):
    assert index.search("aaron ali").rows.empty


def test_search_on_an_empty_table():
    df = pd.DataFrame(columns=["Name", "Number", "Email", "Phone", "Department"])
    assert SearchIndex(df).search("ali").rows.empty


def test_fold_is_stable():
    for text in ("أحمد", "José", "عبد الله", "ABC"):
        assert fold(fold(text)) == fold(text)
