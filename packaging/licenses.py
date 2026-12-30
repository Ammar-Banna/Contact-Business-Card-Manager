"""Put the licence notices beside a packaged build. Called by ``phone_directory.spec``.

The licence texts are copied from the installed packages, so they always match the versions
that were bundled.
"""

from __future__ import annotations

import re
import shutil
import sys
import sysconfig
from collections.abc import Iterable
from importlib import metadata
from pathlib import Path

ROOT = Path(__file__).parent.parent
_LICENSE_FILE = re.compile(r"(licen[cs]es?|copying|notice)\b", re.IGNORECASE)


def _top_level(path: str) -> str:
    """``numpy`` for ``numpy.linalg``, ``numpy/linalg/x.so`` and ``numpy.py`` alike."""
    return re.split(r"[./\\]", path)[0]


def bundled_packages(modules: Iterable[str]) -> list[metadata.Distribution]:
    """The installed packages that *modules* (names or paths inside the build) belong to."""
    names = {_top_level(module) for module in modules}
    # PyInstaller adds its own start-up program to every build.
    found = {"pyinstaller": metadata.distribution("pyinstaller")}
    # Not metadata.packages_distributions(): Python 3.10 misses packages such as PyQt6-Qt6.
    for package in metadata.distributions():
        folders = {f.parts[0] for f in package.files or []}
        if names & {_top_level(f) for f in folders if not f.endswith(".dist-info")}:
            found.setdefault(package.metadata["Name"], package)
    return [found[name] for name in sorted(found, key=str.casefold)]


def _license_files(package: metadata.Distribution) -> list[Path]:
    files = [f for f in package.files or [] if ".dist-info" in f.parts[0]]
    return [
        Path(package.locate_file(f)) for f in files if _LICENSE_FILE.search("/".join(f.parts[1:]))
    ]


def _python_license() -> Path:
    folders = (Path(sys.base_prefix), Path(sysconfig.get_path("stdlib")))
    return next(f / "LICENSE.txt" for f in folders if (f / "LICENSE.txt").is_file())


def write_licenses(app_folder: Path, modules: Iterable[str], version: str) -> None:
    """Create ``LICENSE.txt`` and the ``licenses`` folder in *app_folder*."""
    target = app_folder / "licenses"
    shutil.rmtree(target, ignore_errors=True)
    target.mkdir(parents=True)
    shutil.copy(ROOT / "LICENSE", target / "Phone Directory (source code).txt")
    shutil.copy(ROOT / "assets/fonts/OFL.txt", target / "Tajawal font.txt")
    shutil.copy(_python_license(), target / "Python.txt")

    versions = {}
    for package in bundled_packages(modules):
        name = package.metadata["Name"]
        texts = _license_files(package)
        if not texts:
            raise RuntimeError(
                f"No licence text found for the bundled package {name}. If the program does not "
                "need it, build in a clean virtual environment."
            )
        versions[name] = package.version
        content = "\n\n".join(t.read_text(encoding="utf-8", errors="replace") for t in texts)
        (target / f"{name}.txt").write_text(content, encoding="utf-8")

    notice = (ROOT / "packaging/LICENSE-NOTICE.txt").read_text(encoding="utf-8")
    notice = notice.format(
        version=version,
        pyqt=versions["PyQt6"],
        qt=versions["PyQt6-Qt6"],
        components="\n".join(f"  {name} {number}" for name, number in versions.items()),
    )
    # With a byte order mark and Windows line ends, so that every Notepad shows it properly.
    (app_folder / "LICENSE.txt").write_text(notice, encoding="utf-8-sig", newline="\r\n")
