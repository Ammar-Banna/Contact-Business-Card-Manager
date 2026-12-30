"""Tests for the contact-source readers, merging and importing."""

import time
import zipfile

import pandas as pd
import pytest

from phone_directory.core.directory import (
    DirectoryError,
    merge_contacts,
    normalize,
)
from phone_directory.core.files import safe_name
from phone_directory.core.importer import import_files, inspect_files, unique_path
from phone_directory.core.search import SearchIndex
from phone_directory.core.sources import discover, load_all, read_source
from phone_directory.core.text import clean_value


def find(df, term):
    return SearchIndex(df).search(term).rows


CSV = (
    "Name,Email,Mobile,Department\nAli Hassan,ali@x.com,+966 50 111 2222,IT\nSara,sara@x.com,,HR\n"
)


def write(path, text, encoding="utf-8"):
    path.write_bytes(text.encode(encoding))
    return path


# --------------------------------------------------------------------- formats
def test_csv_headers_are_matched_flexibly(tmp_path):
    df = read_source(write(tmp_path / "people.csv", CSV))
    assert list(df["Name"]) == ["Ali Hassan", "Sara"]
    assert df.loc[0, "Phone"] == "+966 50 111 2222"
    assert df.loc[1, "Department"] == "HR"
    assert set(df["Source"]) == {"people.csv"}


def test_csv_semicolon_delimiter_and_arabic_cp1256(tmp_path):
    text = "الاسم;البريد;الجوال\nمحمد علي;m@x.com;0501112222\n"
    df = read_source(write(tmp_path / "ar.csv", text, encoding="cp1256"))
    assert df.loc[0, "Name"] == "محمد علي"
    assert df.loc[0, "Email"] == "m@x.com"


def test_google_contacts_export_joins_first_and_last_name(tmp_path):
    text = (
        "First Name,Last Name,E-mail 1 - Value,Phone 1 - Value,Organization Name\n"
        "Omar,Khaled,omar@x.com,+966 55 000 1111,Acme\n"
    )
    df = read_source(write(tmp_path / "google.csv", text))
    assert df.loc[0, "Name"] == "Omar Khaled"
    assert df.loc[0, "Email"] == "omar@x.com"
    assert df.loc[0, "Department"] == "Acme"


def test_vcard_parsing(tmp_path):
    vcf = (
        "BEGIN:VCARD\r\nVERSION:3.0\r\nFN:Layla Noor\r\nEMAIL;TYPE=WORK:layla@x.com\r\n"
        "TEL;TYPE=WORK:+966 13 000 0000\r\nTEL;TYPE=CELL:+966 55 222 3333\r\n"
        "ORG:Acme;Sales\r\nEND:VCARD\r\n"
        "BEGIN:VCARD\r\nVERSION:2.1\r\nN:Doe;John;;;\r\nTEL;CELL:+1 555 0100\r\n"
        "NOTE:line one\r\n  folded\r\nEND:VCARD\r\n"
    )
    df = read_source(write(tmp_path / "book.vcf", vcf))
    assert list(df["Name"]) == ["Layla Noor", "John Doe"]
    assert df.loc[0, "Phone"] == "+966 55 222 3333"  # the mobile, not the work line
    assert df.loc[0, "Department"] == "Sales"
    assert df.loc[1, "Phone"] == "+1 555 0100"


def test_json_formats(tmp_path):
    plain = write(tmp_path / "a.json", '[{"name": "A", "email": ["a@x", "b@x"], "ext": 12}]')
    wrapped = write(tmp_path / "b.json", '{"contacts": [{"Name": "B", "tel": "+1 555 0100"}]}')
    assert read_source(plain).loc[0, "Email"] == "a@x"
    assert read_source(plain).loc[0, "Number"] == "12"
    assert read_source(wrapped).loc[0, "Phone"] == "+1 555 0100"


@pytest.mark.parametrize("name", ["bad.json", "bad.csv", "bad.vcf", "bad.xlsx"])
def test_garbage_files_fail_cleanly(tmp_path, name):
    path = write(tmp_path / name, "\x00\x01 not a contact file {{{")
    try:
        df = read_source(path)
    except DirectoryError:
        return
    assert len(df) <= 1  # tolerated by lenient parsers, but never a crash


def test_unsupported_type(tmp_path):
    with pytest.raises(DirectoryError, match="Unsupported"):
        read_source(write(tmp_path / "x.docx", "hi"))


# ------------------------------------------------------------------- cleaning
def test_clean_value_removes_controls_and_bidi_overrides():
    assert clean_value("Ali\u202e evil\x07\nname") == "Ali evil name"
    assert len(clean_value("x" * 10_000)) == 256


def test_name_falls_back_to_email_then_phone():
    df = normalize(pd.DataFrame({"Name": ["", ""], "Email": ["a@x.com", ""], "Phone": ["", "123"]}))
    assert list(df["Name"]) == ["a@x.com", "123"]


# -------------------------------------------------------------------- merging
def test_same_person_in_two_sources_is_merged_first_source_wins(tmp_path):
    write(tmp_path / "1.csv", "Name,Email,Department\nAli Hassan,ALI@x.com,IT\n")
    write(
        tmp_path / "2.csv", "Name,Email,Mobile,Department\nAli H.,ali@x.com,+966 50 111 2222,Ops\n"
    )
    result = load_all([tmp_path])
    df = result.df
    assert len(df) == 1
    assert df.loc[0, "Name"] == "Ali Hassan"  # first wins
    assert df.loc[0, "Department"] == "IT"
    assert df.loc[0, "Phone"] == "+966 50 111 2222"  # blank filled from the 2nd source
    assert df.loc[0, "Source"] == "1.csv, 2.csv"


def test_people_sharing_an_extension_are_not_merged():
    a = normalize(pd.DataFrame({"Name": ["Kyle"], "Number": ["2460"], "Email": ["k@x"]}))
    b = normalize(pd.DataFrame({"Name": ["Bobby"], "Number": ["2460"], "Email": ["b@x"]}))
    assert len(merge_contacts([a, b])) == 2


def test_merged_list_is_sorted_and_reindexed(tmp_path):
    write(tmp_path / "a.csv", "Name,Email\nZed,z@x\n")
    write(tmp_path / "b.csv", "Name,Email\nadam,a@x\nMona,m@x\n")
    df = load_all([tmp_path]).df
    assert list(df["Name"]) == ["adam", "Mona", "Zed"]
    assert list(df.index) == [0, 1, 2]


def test_one_broken_source_does_not_hide_the_others(tmp_path):
    write(tmp_path / "good.csv", CSV)
    write(tmp_path / "bad.json", "{not json")
    result = load_all([tmp_path])
    assert len(result.df) == 2
    assert [s.path.name for s in result.failed] == ["bad.json"]


def test_all_sources_broken_is_reported(tmp_path):
    write(tmp_path / "bad.json", "{not json")
    result = load_all([tmp_path])
    assert result.nothing_readable and result.df.empty
    assert "not valid JSON" in result.failed[0].error


def test_empty_folder_is_an_empty_directory_and_a_missing_file_a_problem(tmp_path):
    empty = load_all([tmp_path])
    assert empty.df.empty and not empty.failed and not empty.nothing_readable
    missing = load_all([tmp_path / "missing.xlsx"])
    assert missing.nothing_readable and "File not found" in missing.failed[0].error


def test_discover_skips_lock_and_hidden_files(tmp_path):
    for name in ("a.csv", "~$a.xlsx", ".hidden.csv", "notes.txt", "B.VCF"):
        write(tmp_path / name, "x")
    files, _ = discover([tmp_path])
    assert [p.name for p in files] == ["a.csv", "B.VCF"]


def test_search_matches_email_and_phone_digits():
    df = normalize(
        pd.DataFrame(
            {
                "Name": ["Ali"],
                "Number": ["5803"],
                "Email": ["ali@corp.com"],
                "Phone": ["+966 54 918 2736"],
            }
        )
    )
    assert len(find(df, "corp.com")) == 1
    assert len(find(df, "549182")) == 1  # phone, ignoring spaces
    assert len(find(df, "9182")) == 0  # short digit queries only match extensions
    assert len(find(df, "5803")) == 1


# ------------------------------------------------------------ hostile input
def test_oversized_file_is_rejected(tmp_path, monkeypatch):
    monkeypatch.setenv("PHONE_DIRECTORY_MAX_MB", "0.001")
    with pytest.raises(DirectoryError, match="too large"):
        read_source(write(tmp_path / "big.csv", CSV * 200))


def _xlsx_with_sheet_xml(tmp_path, sheet_xml):
    src = tmp_path / "ok.xlsx"
    pd.DataFrame({"Name": ["A"]}).to_excel(src, index=False)
    out = tmp_path / "evil.xlsx"
    with zipfile.ZipFile(src) as zin, zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as zout:
        for item in zin.infolist():
            data = zin.read(item.filename)
            zout.writestr(
                item, sheet_xml.encode() if item.filename == "xl/worksheets/sheet1.xml" else data
            )
    return out


def test_xlsx_entity_bomb_is_rejected_quickly(tmp_path):
    bomb = (
        '<?xml version="1.0"?><!DOCTYPE x [<!ENTITY a "aaaaaaaaaa">'
        '<!ENTITY b "&a;&a;&a;&a;&a;&a;&a;&a;&a;&a;">'
        '<!ENTITY c "&b;&b;&b;&b;&b;&b;&b;&b;&b;&b;">'
        '<!ENTITY d "&c;&c;&c;&c;&c;&c;&c;&c;&c;&c;">]>'
        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">&d;</worksheet>'
    )
    started = time.perf_counter()
    with pytest.raises(DirectoryError, match="Could not read"):
        read_source(_xlsx_with_sheet_xml(tmp_path, bomb))
    assert time.perf_counter() - started < 5


def test_xlsx_external_entity_is_not_resolved(tmp_path):
    secret = tmp_path / "secret.txt"
    secret.write_text("TOP-SECRET-VALUE")
    xxe = (
        f'<?xml version="1.0"?><!DOCTYPE x [<!ENTITY e SYSTEM "file://{secret}">]>'
        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">&e;</worksheet>'
    )
    with pytest.raises(DirectoryError) as info:
        read_source(_xlsx_with_sheet_xml(tmp_path, xxe))
    assert "TOP-SECRET-VALUE" not in str(info.value)


def test_zip_bomb_is_rejected(tmp_path, monkeypatch):
    from phone_directory.core.sources import base, excel

    path = tmp_path / "ok.xlsx"
    pd.DataFrame({"Name": ["A"]}).to_excel(path, index=False)
    monkeypatch.setattr(excel, "MAX_UNCOMPRESSED_BYTES", 10)
    assert base.MAX_UNCOMPRESSED_BYTES > 10
    with pytest.raises(DirectoryError, match="unreasonable size"):
        read_source(path)


# --------------------------------------------------------------------- import
def test_import_copies_valid_files_and_never_overwrites(tmp_path):
    src, dest = tmp_path / "in", tmp_path / "data"
    src.mkdir()
    good = write(src / "people.csv", CSV)
    first = import_files([good], dest)
    second = import_files([good], dest)
    assert [f.path.name for f in first] == ["people.csv"]
    assert [f.path.name for f in second] == ["people (2).csv"]
    assert len(list(dest.iterdir())) == 2


def test_inspection_rejects_bad_files_without_copying(tmp_path):
    src, dest = tmp_path / "in", tmp_path / "data"
    src.mkdir()
    result = inspect_files(
        [write(src / "a.json", "{bad"), write(src / "b.txt", "x"), write(src / "c.csv", "Name\n")],
        None,
    )
    assert not result.valid
    assert len(result.rejected) == 3
    assert not dest.exists() or not list(dest.iterdir())


def test_safe_name_cannot_escape_or_hide():
    assert safe_name("../../etc/passwd.csv") == "passwd.csv"
    assert safe_name("~$lock.xlsx") == "__lock.xlsx"
    assert safe_name(".hidden.csv") == "hidden.csv"
    assert safe_name("a<b>|c.csv") == "a_b__c.csv"


def test_unique_path(tmp_path):
    (tmp_path / "a.csv").write_text("x")
    assert unique_path(tmp_path, "a.csv").name == "a (2).csv"


def test_bundled_sample_still_loads_through_load_all():
    from phone_directory import config

    result = load_all([config.DATA_DIR])
    assert len(result.df) == 201
    assert not result.failed
