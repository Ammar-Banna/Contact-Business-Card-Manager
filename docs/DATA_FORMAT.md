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

Header names are matched case-insensitively with aliases, English or Arabic, for example
`Full name`, `Mobile`, `Cell`, `E-mail`, `Extension`, `Company`, and Google/Outlook
`First name` + `Last name` (joined). Column order does not matter and extra columns are ignored.

## Cleaning rules

- Control characters and bidirectional override characters are removed; line breaks become spaces.
- Each field is cut at **256 characters**.
- If `Name` is empty the row falls back to the e-mail, then phone, then extension; rows with
  nothing at all are dropped.
- Empty cells are shown as `N/A`. Extensions need not be unique.
- Limits: files over **50 MB** (`PHONE_DIRECTORY_MAX_MB`), more than **500,000 rows** or more than
  **200 MB uncompressed** inside an Excel file are rejected.

## Merging several sources

1. Sources are read in order (explicit list first, then folder contents alphabetically).
2. Two rows are the same person if they share an e-mail address, otherwise the same name and
   phone digits, otherwise the same name and extension.
3. The first source wins; its blanks are filled from later ones. The `Source` column lists every file.
4. The result is sorted by name (case-insensitive).

> Known limit: someone with an e-mail in one file but only name + phone in another is not merged.

A file that cannot be read is skipped and counted in the footer (`3 sources · 1 failed`);
the others still load. If a reload fails entirely, the previous data stays on screen.

## Importing

The **+** button (or dropping files onto the window) parses each file first; only valid files are
copied into `data/`, under a safe name, and never over an existing file.

## Editing while the app is running

Save a file and the app reloads within a second, or press <kbd>F5</kbd>. A file caught half-written
is retried automatically.

## Search

Matches name, extension and e-mail. Phone numbers are matched by digits only once at least
6 digits are typed. Searching waits 150 ms after the last keystroke. Above 20,000 results the list
shows the first 20,000 with a note to type more.
