# Contact data

Contacts are read from every supported file in the `data/` folder, or from the
files and folders listed in `PHONE_DIRECTORY_SOURCES` (separated by `;` on Windows,
`:` elsewhere). `PHONE_DIRECTORY_FILE` still works for a single file.

## Supported formats

| Format | Extensions | Notes |
|---|---|---|
| Excel | `.xlsx` `.xlsm` | First worksheet. Must be a genuine workbook; XML entity tricks and zip bombs are rejected |
| CSV | `.csv` `.tsv` | UTF-8 (with or without BOM), UTF-16 or Windows-1256; delimiter detected |
| vCard | `.vcf` | `FN`/`N`, `EMAIL`, `TEL` (cell vs other), `ORG`; quoted-printable supported |
| JSON | `.json` | A list of objects, or `{"contacts": [...]}` |

Hidden files and Office lock files (`~$...`) are ignored.

## Columns

| Column | Required | Example | Shown as |
|---|:---:|---|---|
| `Name` | ✅ | `Aaron James Smith` | List and card title |
| `Number` | — | `8569` | Extension; the card shows `Ext. 8569` |
| `Email` | — | `aaron.smith@company.com` | Click to send an e-mail |
| `Phone` | — | `+966 54 918 2736` | Mobile; click to open a WhatsApp chat |
| `Department` | — | `IT` | Coloured strip at the bottom of the card |

Header names are matched with aliases, English or Arabic, for example `Full name`, `Mobile`,
`E-mail`, `Extension`, `Company`, `رقم الجوال`, `البريد الإلكتروني`, and Google/Outlook
`First name` + `Last name` (joined). Case, punctuation, Arabic spelling variants and `ال` do not
matter. The full list is in `phone_directory/core/columns.py`.

If several columns fit, each contact gets the best one that is filled: a mobile number before an
office phone, a department before a company. Column order does not matter; other columns are ignored,
and the import preview names them.

## Cleaning rules

- Control, direction and other invisible characters are removed; line breaks become spaces.
- Each field is cut at **256 characters**.
- If `Name` is empty the row falls back to the e-mail, then phone, then extension; rows with
  nothing at all are dropped.
- Empty cells are shown as `N/A`. Extensions need not be unique.
- Limits: files over **50 MB** (`PHONE_DIRECTORY_MAX_MB`), more than **500,000 rows** or more than
  **200 MB uncompressed** inside an Excel file are rejected.

## Merging several sources

1. Sources are read in order (explicit list first, then folder contents alphabetically).
2. Two rows are the same person if they share an e-mail address and their names agree, otherwise
   the same name and phone number, otherwise the same name and extension. Names agree when one is a
   shorter form of the other (`Ali H.` and `Ali Omar Hassan`) and the phone numbers do not differ,
   so people behind a shared address such as `info@` stay separate.
3. The first source wins; its blanks are filled from later ones. The `Source` column lists every file.
4. The result is sorted by name (case-insensitive).

> Known limit: someone with an e-mail in one file but only name + phone in another is not merged.

A file that cannot be read is skipped and counted in the footer (`3 sources · 1 failed`);
the others still load. If a reload fails entirely, the previous data stays on screen.

## Importing

The **+** button (or dropping files onto the window) reads each file first and shows a preview:
how many contacts are new, how many are already known, and the rows to check (broken CSV lines,
invalid e-mails, names without any contact details, columns that are not used). After you confirm, the files are copied into
the first folder being read (`data/` by default), under a safe name and never over an existing
file. If one copy fails, all of them are removed again.

*Undo last import* (in the **⋯** menu, until the app is closed) moves the copies to the recycle
bin. It refuses if you edited a copy in the meantime.

The Windows version starts with sample contacts. The first import offers to remove them, and so does
the **⋯** menu. A sample file that you edited is yours and is never removed.

## WhatsApp numbers

WhatsApp needs the country code. For a number written without it (`0549182736`), the app asks for
the code once and remembers it; change it under **⋯ → Country code for WhatsApp**. The contact file
is not changed.

## Exporting

**⋯ → Export all contacts** writes the merged list to `.xlsx` or `.csv`. An exported workbook can
be used as a source again without losing anything. Text that a spreadsheet would run as a formula
is stored as text; in CSV it gets a leading `'`.

## Editing while the app is running

Save a file and the app reloads within a second, or press <kbd>F5</kbd>. A file caught half-written
is retried automatically.

## Search

Every word typed must appear in the name, extension, e-mail or department, in any order. Phone
numbers are matched once at least 6 digits are typed, with or without the country code. These differences are ignored:

- upper/lower case and accents (`jose` finds `José`);
- Arabic hamza forms, vowel marks, `ة`/`ه`, `ى`/`ي`, `عبد الله`/`عبدالله`, and Arabic digits.

Only when nothing matches, names spelled almost the same are shown, and the footer says so.
Above 20,000 contacts the search waits 150 ms after the last keystroke, and the list shows the
first 20,000 results.
