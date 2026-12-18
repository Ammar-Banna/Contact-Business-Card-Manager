# Security

Phone Directory is a local desktop app. It opens no network ports and sends nothing anywhere.
The realistic threat is a **hostile contact file** (for example one received by e-mail) or
hostile text inside a contact.

## What is defended

| Threat | Defence |
|---|---|
| XML entity expansion / XXE in `.xlsx` | `defusedxml` is mandatory; the file is rejected otherwise |
| Zip bomb | Uncompressed size capped at 200 MB; file size capped at 50 MB; rows capped at 500,000 |
| Rich-text/HTML injection in labels | Every contact label is plain text |
| E-mail header injection through `mailto:` | Addresses are validated strictly before the link is opened |
| Bidirectional spoofing, control characters | Stripped when data is cleaned |
| Predictable temp files when sharing a card | Private `0700` temp folder, random name, removed on exit |
| Personal data in logs | Debug log records counts and file names, never names, numbers or e-mails |
| Two copies fighting over a file | Single instance per user |
| Vulnerable dependencies | `pip-audit` in CI, Dependabot weekly updates |

## Not covered

- The files on disk are not encrypted; protect them with the operating system.
- Contact data is personal data. If you use real people's details, you are responsible for
  having a lawful basis and for deleting data on request (delete the line or file).
- The bundled font `cocon-next-arabic.ttf` has its own licence; confirm it allows redistribution.

## Reporting a vulnerability

Please open a private security advisory on GitHub rather than a public issue.
