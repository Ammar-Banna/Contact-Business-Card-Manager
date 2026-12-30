# Security

Phone Directory is a local desktop app. It opens no network ports and sends nothing anywhere.
The realistic threat is a **hostile contact file** (for example one received by e-mail) or
hostile text inside a contact.

## What is defended

| Threat | Defence |
|---|---|
| XML entity expansion / XXE in `.xlsx` | `defusedxml` is mandatory; the file is rejected otherwise |
| Zip bomb | Uncompressed size capped at 200 MB; file size capped at 50 MB; rows capped at 500,000 |
| Small file that claims millions of cells | Only recognised columns are stored; at most 256 are looked at in a table |
| Rich-text/HTML injection in labels | Every contact label is plain text |
| E-mail header injection through `mailto:` | Addresses are validated strictly before the link is opened |
| Bidirectional spoofing, control and invisible characters | Stripped when data is cleaned |
| Predictable temp files when sharing a card | Private `0700` temp folder, random name, removed on exit |
| Formulas in exported files (CSV/Excel injection) | Stored as text |
| Technical details in error messages | Messages are plain; details go to the log |
| Personal data in logs | The log records counts and file names, never names, numbers, e-mails or parser messages |
| Two copies fighting over a file | Single instance per user |
| Vulnerable dependencies | `pip-audit` in CI, Dependabot weekly updates |

## Not covered

- The files on disk are not encrypted; protect them with the operating system.
- Contact data is personal data. If you use real people's details, you are responsible for
  having a lawful basis and for deleting data on request (delete the line or file).

## Reporting a vulnerability

Please open a private security advisory on GitHub rather than a public issue.
