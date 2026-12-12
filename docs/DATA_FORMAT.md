# Spreadsheet format

The directory is read from `data/Phone directory.xlsx` (first worksheet).
Use the `PHONE_DIRECTORY_FILE` environment variable to load a different file.

## Columns

| Column | Required | Example | Shown as |
|---|:---:|---|---|
| `Name` | ✅ | `Aaron James Smith` | List and card title |
| `Number` | ✅ | `8569` | Internal extension; the card shows `Ext. 8569` (or a full number, see below) |
| `Email` | ✅ | `aaron.smith@company.com` | Click to send an e-mail |
| `Phone` | — | `+966 54 918 2736` | Mobile; click to open a WhatsApp chat |
| `Department` | — | `IT` | Coloured strip at the bottom of the card |

- Column order does not matter, and extra columns are ignored.
- Spaces around header names are ignored (`"Department "` works).
- Empty cells are shown as `N/A`; completely empty rows are skipped.
- Extensions do **not** have to be unique.
- To show full landline numbers instead of `Ext. 8569`, set `LANDLINE_PREFIX`
  in `phone_directory/config.py` (for example `"+1 555 010 "`).

## Editing while the app is running

Save the workbook and the app reloads within a second. You can also press
<kbd>F5</kbd>. If the file cannot be read, for example because a required
column was renamed, the app keeps showing the previous data and reports the
problem in its footer.
