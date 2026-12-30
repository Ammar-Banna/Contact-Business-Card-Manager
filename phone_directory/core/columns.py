"""Recognising the columns of a contact table by their headers, in English and Arabic."""

from __future__ import annotations

import re
from typing import Any

import pandas as pd

from phone_directory.core.text import clean_value, fold

#: The fields of a contact, in display order.
CONTACT_COLUMNS: tuple[str, ...] = ("Name", "Number", "Email", "Phone", "Department")

_ARTICLE = re.compile(r"\bال(?=\w{2})")
_PUNCTUATION = re.compile(r"[^0-9a-z\u0600-\u06ff]")


def header_key(header: Any) -> str:
    """The part of a header that matters.

    ``"E-mail 1 - Value"`` becomes ``"email1value"``. Arabic spelling variants and the
    article are ignored, so "البريد الإلكتروني" equals "بريد الكتروني".
    """
    return _PUNCTUATION.sub("", _ARTICLE.sub("", fold(str(header))))


def _keys(*headers: str) -> tuple[str, ...]:
    return tuple(dict.fromkeys(map(header_key, headers)))


#: Headers of each field, best first: a blank mobile number falls back to the office phone.
_FIELD_KEYS: dict[str, tuple[str, ...]] = {
    "Name": _keys(
        *("name", "full name", "display name", "fn", "contact name", "employee name", "contact"),
        *("الاسم", "الاسم الكامل", "الاسم الثلاثي", "الاسم الرباعي"),
        *("اسم الموظف", "اسم جهة الاتصال", "جهة الاتصال"),
    ),
    "Number": _keys(
        *("number", "extension", "ext", "internal number"),
        *("التحويلة", "رقم التحويلة", "الرقم الداخلي", "الرقم"),
    ),
    "Email": _keys(
        *("email", "email address", "mail", "email 1 value", "email 2 address", "email 2 value"),
        *("البريد", "البريد الإلكتروني", "عنوان البريد الإلكتروني", "الإيميل"),
    ),
    "Phone": _keys(
        *("mobile", "mobile phone", "mobile number", "cell", "cell phone"),
        *("الجوال", "رقم الجوال", "الموبايل", "رقم الموبايل", "المحمول", "رقم المحمول", "الواتساب"),
        *("phone", "phone number", "tel", "telephone", "primary phone", "phone 1 value"),
        *("الهاتف", "رقم الهاتف", "التلفون", "رقم التلفون", "رقم التواصل"),
        *("business phone", "work phone", "home phone", "phone 2 value"),
        *("هاتف العمل", "هاتف المكتب", "هاتف المنزل"),
    ),
    "Department": _keys(
        *("department", "dept", "organization department", "القسم", "اسم القسم", "الإدارة"),
        *("organization", "organisation", "organization name", "company", "org"),
        *("الجهة", "الشركة", "المؤسسة"),
    ),
}
#: A name given in pieces, as Google and Outlook export it.
_NAME_PARTS: tuple[tuple[str, ...], ...] = (
    _keys("first name", "given name", "الاسم الأول"),
    _keys("middle name", "additional name", "الاسم الأوسط", "اسم الأب"),
    _keys("last name", "family name", "surname", "الاسم الأخير", "اسم العائلة", "اللقب"),
)

KNOWN_KEYS = frozenset(key for keys in (*_FIELD_KEYS.values(), *_NAME_PARTS) for key in keys)


def map_columns(df: pd.DataFrame) -> pd.DataFrame:
    """Clean the recognised columns of *df* and rename them to the contact fields.

    When several columns fit one field, each contact gets the first that is not blank.
    Fields without any column are left out, and so are unknown columns.
    """
    columns: dict[str, pd.Series] = {}
    for header in df.columns:
        key = header_key(header)
        if key in KNOWN_KEYS and key not in columns:
            columns[key] = df[header].astype(object).map(clean_value)

    candidates = {
        field: [columns[key] for key in keys if key in columns]
        for field, keys in _FIELD_KEYS.items()
    }
    parts = [columns[key] for keys in _NAME_PARTS for key in keys if key in columns]
    if parts:
        joined = [" ".join(filter(None, row)) for row in zip(*parts, strict=True)]
        candidates["Name"].append(pd.Series(joined, index=df.index, dtype=object))

    return pd.DataFrame({field: _first_filled(c) for field, c in candidates.items() if c})


def _first_filled(candidates: list[pd.Series]) -> pd.Series:
    result = candidates[0]
    for other in candidates[1:]:
        result = result.where(result != "", other)
    return result
