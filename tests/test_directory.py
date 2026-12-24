"""Tests for the Qt-free data layer."""

import math

import pandas as pd
import pytest

from phone_directory import config
from phone_directory.core.directory import (
    DirectoryError,
    clean_value,
    contact_at,
    normalize,
)
from phone_directory.core.search import SearchIndex
from phone_directory.core.sources import read_source
from phone_directory.utils.helpers import digits_only


def find(df, term):
    return SearchIndex(df).search(term).rows


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        (None, ""),
        (math.nan, ""),
        (1234.0, "1234"),
        (12.5, "12.5"),
        (8569, "8569"),
        ("  Sales ", "Sales"),
    ],
)
def test_clean_value(raw, expected):
    assert clean_value(raw) == expected


def test_normalize_strips_headers_and_fills_optional_columns():
    raw = pd.DataFrame({"Name ": ["Ali"], " Number": [101.0], "Email ": [None]})
    df = normalize(raw)
    assert list(df.columns) == ["Name", "Number", "Email", "Phone", "Department"]
    assert df.iloc[0].to_dict() == {
        "Name": "Ali",
        "Number": "101",
        "Email": "",
        "Phone": "",
        "Department": "",
    }


def test_normalize_drops_empty_rows():
    raw = pd.DataFrame({"Name": ["Ali", None], "Number": [1, None], "Email": ["a@x", None]})
    assert len(normalize(raw)) == 1


def test_normalize_reports_missing_required_columns():
    with pytest.raises(DirectoryError, match="Name"):
        normalize(pd.DataFrame({"Number": [1], "Email": ["a@x"]}))


def test_read_source_missing_file(tmp_path):
    with pytest.raises(DirectoryError, match="File not found"):
        read_source(tmp_path / "nope.xlsx")


def test_read_source_rejects_non_excel(tmp_path):
    bad = tmp_path / "bad.xlsx"
    bad.write_text("not a workbook")
    with pytest.raises(DirectoryError, match="not a valid Excel"):
        read_source(bad)


@pytest.fixture
def people():
    return normalize(
        pd.DataFrame(
            {
                "Name": ["Aaron Smith", "Kyle Dixon", "Bobby Walker", "محمد علي"],
                "Number": [8569, 2460, 2460, 1111],
                "Email": ["a@x", "k@x", "b@x", "m@x"],
            }
        )
    )


def test_filter_is_case_insensitive(people):
    assert list(find(people, "aaron")["Name"]) == ["Aaron Smith"]


def test_filter_by_number(people):
    assert list(find(people, "246")["Name"]) == ["Kyle Dixon", "Bobby Walker"]


def test_filter_arabic(people):
    assert list(find(people, "محمد")["Name"]) == ["محمد علي"]


def test_filter_treats_regex_characters_literally(people):
    assert find(people, "(").empty


def test_empty_search_returns_everything(people):
    assert len(find(people, "   ")) == len(people)


def test_contact_at_uses_row_not_extension(people):
    """Two people share extension 2460; each row must resolve to its own person."""
    results = find(people, "2460")
    names = [contact_at(people, index)["Name"] for index in results.index]
    assert names == ["Kyle Dixon", "Bobby Walker"]


def test_digits_only():
    assert digits_only("+966 54 918 2736") == "966549182736"


def test_bundled_workbook_loads():
    df = read_source(config.DATA_DIR / "Phone directory.xlsx")
    assert len(df) > 0
    assert {"Name", "Number", "Email", "Phone", "Department", "Source"} <= set(df.columns)
