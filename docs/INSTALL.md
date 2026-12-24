# Install, update and remove (Windows)

[العربية](INSTALL.ar.md)

Needs 64-bit Windows 10 (version 1809) or newer. Both downloads are on the
[releases page](https://github.com/Ammar-Banna/Contact-Business-Card-Manager/releases/latest):

| File | For whom | Contacts are kept in |
|---|---|---|
| `Phone-Directory-x.y.z-Setup.exe` | Most people | `%LOCALAPPDATA%\phone-directory\data` |
| `Phone-Directory-x.y.z-portable.zip` | USB sticks, or no administrator rights | the `data` folder beside the program |

## Install

1. Run `Setup.exe`. The file is not digitally signed, so Windows may show *Windows protected your
   PC*. If you downloaded it from the page above, choose **More info → Run anyway**.
2. Allow the administrator prompt. It is needed only to install, not to use the program.
3. Choose whether you want a desktop shortcut, then **Install**.

The program is installed in `C:\Program Files\Phone Directory`, with a Start menu shortcut. Each
Windows user has their own contacts. To add your files, use **+** in the program, or
**⋯ → Open the contacts folder**.

**Portable:** unpack the zip into a folder you can write to and start `Phone Directory.exe`.

## Update

Close the program and run the newer `Setup.exe`; do not uninstall first. Only program files are
replaced. Contacts, imported files and the language setting stay as they are.

**Portable:** unpack the new zip over the old folder. It contains no `data` folder, so your
contacts are not overwritten.

### If your contacts were beside the program

If the installed program finds a `data` folder beside it and you have no contacts in AppData yet,
it copies them there the first time it starts. The old folder is kept: renamed to
`data (moved to AppData)` where Windows permits, otherwise left as it was. It is no longer read.

To move from the portable version, install, then import the files of its `data` folder with **+**.

## Remove

**Settings → Apps → Installed apps → Phone Directory → Uninstall.** After removing the program it
asks about your contacts:

- **Keep my contacts** (the default): they are there again if you reinstall.
- **Delete my contacts and settings**: permanently deletes `%LOCALAPPDATA%\phone-directory`.

A silent uninstall (`unins000.exe /VERYSILENT`) cannot ask, so it always keeps them. The question
covers the Windows account that runs the uninstaller; contacts of other users of the computer
stay, and so do yours if you had to enter another person's administrator password.

**Portable:** delete the folder. Your contacts are inside it, so copy `data` first if you need
them. The language setting and error log are in `%LOCALAPPDATA%\phone-directory`.
