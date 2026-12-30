# Builds the installer and the portable zip into dist\release.
# Needs: pip install -r requirements.txt pyinstaller, and Inno Setup 6.4 or newer.
param([string]$Version = "")
$ErrorActionPreference = "Stop"
Set-Location (Split-Path $PSScriptRoot)

if (-not $Version) { $Version = python -c "import phone_directory; print(phone_directory.__version__)" }
$iscc = "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe"
$arabic = "${env:ProgramFiles(x86)}\Inno Setup 6\Languages\Arabic.isl"
if (-not (Test-Path $iscc) -or -not (Test-Path $arabic)) { throw "Inno Setup 6.4 or newer is required." }

python -m PyInstaller --noconfirm phone_directory.spec
if ($LASTEXITCODE) { throw "PyInstaller failed" }
$app = "dist\Phone Directory"
# A data folder in a release would overwrite the user's contacts.
if (Test-Path "$app\data") { throw "$app must not contain a data folder" }

# The packaged program contains PyQt6 and is distributed under the GPL.
if (-not (Test-Path "$app\LICENSE.txt")) { throw "The licence notice is missing" }

New-Item -ItemType Directory -Force dist\release | Out-Null
& $iscc /Qp "/DAppVersion=$Version" packaging\installer.iss
if ($LASTEXITCODE) { throw "Inno Setup failed" }

Copy-Item packaging\portable.txt $app
Compress-Archive -Force -Path $app -DestinationPath "dist\release\Phone-Directory-$Version-portable.zip"
Remove-Item "$app\portable.txt"
Get-ChildItem dist\release | Format-Table Name, Length
