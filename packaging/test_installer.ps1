# Installs, updates, runs and removes the real installer. Run ONLY on a throwaway machine
# (GitHub Actions): it deletes %LOCALAPPDATA%\phone-directory of the current user.
param([Parameter(Mandatory)][string]$Old, [Parameter(Mandatory)][string]$New,
      [Parameter(Mandatory)][string]$Zip, [Parameter(Mandatory)][string]$Version)
$ErrorActionPreference = "Stop"
if (-not $env:GITHUB_ACTIONS) { throw "This script changes the machine; it only runs in CI." }

$App = "$env:ProgramFiles\Phone Directory"
$Exe = "$App\Phone Directory.exe"
$User = "$env:LOCALAPPDATA\phone-directory"
$Data = "$User\data"
$Shots = "$PWD\dist\screenshots"
$Desktop = "$env:PUBLIC\Desktop\Phone Directory.lnk"
$Start = "$env:ProgramData\Microsoft\Windows\Start Menu\Programs\Phone Directory.lnk"
New-Item -ItemType Directory -Force $Shots | Out-Null
Add-Type -AssemblyName UIAutomationClient, UIAutomationTypes, System.Windows.Forms, System.Drawing

$Failed = @()
# Runs one group of checks; a failure is reported at the end so that the others still run.
function Step($title, [scriptblock]$body) {
    Write-Host $title
    try { . $body } catch {
        Write-Host "  FAILED: $_ (line $($_.InvocationInfo.ScriptLineNumber))"
        $script:Failed += $title
    }
    Get-Process "Phone Directory" -ErrorAction SilentlyContinue | Stop-Process -Force
}
function Check($condition, $text) {
    if (-not $condition) { Shot "failure"; throw $text }
    Write-Host "  ok  $text"
}
function Shot($name) {
    $b = [System.Windows.Forms.SystemInformation]::VirtualScreen
    $bmp = New-Object System.Drawing.Bitmap $b.Width, $b.Height
    [System.Drawing.Graphics]::FromImage($bmp).CopyFromScreen($b.Location, [System.Drawing.Point]::Empty, $b.Size)
    $bmp.Save("$Shots\$name.png")
}
function Entry {
    Get-ItemProperty "HKLM:\Software\Microsoft\Windows\CurrentVersion\Uninstall\*" |
        Where-Object { $_.PSObject.Properties["DisplayName"] -and $_.DisplayName -like "Phone Directory*" }
}
function Install($setup, $lang = "en") {
    $p = Start-Process $setup "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/LANG=$lang", "/LOG=$PWD\dist\setup.log" -Wait -PassThru
    if ($p.ExitCode) { Get-Content dist\setup.log -Tail 30 }
    Check ($p.ExitCode -eq 0) "setup finished"
}
function Check-Licenses($folder) {
    Check ((Get-Content "$folder\LICENSE.txt" -Raw) -match "GNU General") "the GPL notice is beside the program"
    Check ((Get-Content "$folder\licenses\PyQt6.txt" -Raw) -match "TERMS AND CONDITIONS") "with the full GPL text"
}
# Starts the program and returns the "Loaded N contacts" line it logs.
function Run-App($path, $shot = "", [switch]$Leave) {
    $log = "$User\logs\phone-directory.log"
    Remove-Item $log -ErrorAction SilentlyContinue
    $p = Start-Process $path -PassThru
    $line = Wait-Loaded $log
    Start-Sleep 2
    if ($shot) { Shot $shot }
    if ($Leave) { return $p }
    Stop-Process -Id $p.Id -Force; $p.WaitForExit()
    return $line
}
function Wait-Loaded($log) {
    foreach ($i in 1..60) {
        Start-Sleep 1
        if (-not (Test-Path $log)) { continue }  # a missing folder is a terminating error
        $hit = Select-String -Path $log -Pattern "Loaded \d+ contacts.*" -ErrorAction SilentlyContinue | Select-Object -Last 1
        if ($hit) { return $hit.Matches[0].Value }
    }
    Shot "failure"
    if (Test-Path $log) { Get-Content $log }
    Get-Process "Phone Directory" -ErrorAction SilentlyContinue | Format-List Id, StartTime, MainWindowTitle | Out-Host
    throw "the program did not load any contacts"
}
# Clicks a button (by the start of its name) in a window of the uninstaller.
function Click($pattern, $shot = "") {
    $isButton = New-Object System.Windows.Automation.PropertyCondition(
        [System.Windows.Automation.AutomationElement]::ControlTypeProperty, [System.Windows.Automation.ControlType]::Button)
    foreach ($i in 1..120) {
        Start-Sleep -Milliseconds 500
        $ids = @(Get-Process | Where-Object { $_.Name -like "_unins*" -or $_.Name -like "unins*" -or $_.Name -like "_iu*" } | ForEach-Object Id)
        $windows = [System.Windows.Automation.AutomationElement]::RootElement.FindAll("Children", [System.Windows.Automation.Condition]::TrueCondition)
        foreach ($w in $windows) {
            try {
                if ($ids -notcontains $w.Current.ProcessId) { continue }
                foreach ($b in $w.FindAll("Descendants", $isButton)) {
                    if ($b.Current.Name -match $pattern) {
                        if ($shot) { Start-Sleep 1; Shot $shot }
                        $label = $b.Current.Name -replace '\s+', ' '
                        $b.GetCurrentPattern([System.Windows.Automation.InvokePattern]::Pattern).Invoke()
                        Write-Host "  clicked: $label"
                        return
                    }
                }
            } catch [System.Windows.Automation.ElementNotAvailableException] { }
        }
    }
    Shot "failure"; throw "no button matching $pattern"
}
function Uninstall-Interactive($choice, $shot) {
    Start-Process "$App\unins000.exe"
    Click '^&?Yes'
    Click $choice $shot
    Click '^OK'
    foreach ($i in 1..40) { if (-not (Test-Path $Exe) -and -not (Entry)) { break }; Start-Sleep -Milliseconds 500 }
    Start-Sleep 2
}
function Hashes {
    $files = @(Get-ChildItem $User -Recurse -File -Exclude *.log*, app.lock)
    # Comparing nothing with nothing would always pass.
    foreach ($name in "mine.csv", "settings.json") { if ($files.Name -notcontains $name) { throw "$name is missing" } }
    ($files | Get-FileHash | ForEach-Object { "$($_.Path) $($_.Hash)" }) -join "`n"
}

Remove-Item $User -Recurse -Force -ErrorAction SilentlyContinue

Step "1. New installation" {
    Install $Old
    Check (Test-Path $Exe) "program is in Program Files"
    Check (Test-Path $Desktop) "desktop shortcut"
    Check (Test-Path $Start) "Start menu shortcut"
    Check ((New-Object -ComObject WScript.Shell).CreateShortcut($Desktop).TargetPath -eq $Exe) "shortcut target"
    Check (@(Entry).Count -eq 1) "listed once in Windows settings"
    Check (-not (Test-Path $User)) "setup itself writes nothing to the user's folder"
}

Step "2. Update over a version that kept contacts beside the program" {
    New-Item -ItemType Directory "$App\data" | Out-Null
    "Name,Email`nLegacy Person,l@x.com`nSecond Person,s@x.com" | Set-Content "$App\data\mine.csv" -Encoding utf8
    "x" | Set-Content "$App\_internal\stale.txt"; "x" | Set-Content "$App\portable.txt"
    $before = (Get-FileHash "$App\data\mine.csv").Hash
    Install $New
    Check ((Get-FileHash "$App\data\mine.csv").Hash -eq $before) "setup left those contacts alone"
    Check (-not (Test-Path "$App\_internal\stale.txt")) "old program files are gone"
    Check (@(Entry).Count -eq 1 -and (Entry).DisplayVersion -eq $Version) "one entry, version $Version"
    Check ((Run-App $Exe "app-installed") -like "Loaded 2 contacts*") "program reads the moved contacts"
    Check ((Get-FileHash "$Data\mine.csv").Hash -eq $before) "contacts are in AppData, unchanged"
    Check (-not (Test-Path "$Data\Phone directory.xlsx")) "no sample mixed in"
}

Step "3. Update again with edited contacts and settings" {
    "Name,Email`nEdited,e@x.com" | Set-Content "$Data\mine.csv" -Encoding utf8
    '{"language": "ar"}' | Set-Content "$User\settings.json" -Encoding ascii
    $before = Hashes
    Install $New
    Check ((Hashes) -eq $before) "every user file is unchanged"
    Check ((Run-App $Exe "app-arabic") -like "Loaded 1 contacts*") "program starts with the edited contacts"
}

Step "4. Setup refuses to update while the program is running" {
    $running = Run-App $Exe -Leave
    $p = Start-Process $New "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART" -Wait -PassThru
    Check ($p.ExitCode -ne 0 -and -not $running.HasExited) "setup stopped, program still running"
    Stop-Process -Id $running.Id -Force; $running.WaitForExit()
}

Step "5. A standard user, without administrator rights" {
    $secret = "Pd!$([guid]::NewGuid())"
    $secure = ConvertTo-SecureString $secret -AsPlainText -Force
    New-LocalUser "pdtester" -Password $secure | Out-Null
    Add-LocalGroupMember -SID "S-1-5-32-545" -Member "pdtester" -ErrorAction SilentlyContinue
    $credential = New-Object PSCredential "pdtester", $secure
    $p = Start-Process cmd.exe "/c echo x > `"$App\probe.txt`"" -Credential $credential -LoadUserProfile -WorkingDirectory C:\ -Wait -PassThru
    Check (-not (Test-Path "$App\probe.txt")) "this user cannot write to Program Files"
    # Show which environment this user really gets: a program started with the administrator's
    # LOCALAPPDATA would prove nothing.
    $out = "C:\Users\Public\env.txt"
    Start-Process cmd.exe "/c set > $out" -Credential $credential -LoadUserProfile -WorkingDirectory C:\ -Wait
    Write-Host "  inherited: $((Select-String -Path $out -Pattern '^LOCALAPPDATA=.*').Line)"
    Start-Process cmd.exe "/c set > $out" -Credential $credential -LoadUserProfile -UseNewEnvironment -WorkingDirectory C:\ -Wait
    Write-Host "  new:       $((Select-String -Path $out -Pattern '^LOCALAPPDATA=.*').Line)"
    # The way Windows starts it from a shortcut: with this user's own environment.
    $command = "/c set `"LOCALAPPDATA=C:\Users\pdtester\AppData\Local`" && set `"USERPROFILE=C:\Users\pdtester`" && set `"TEMP=C:\Users\pdtester\AppData\Local\Temp`" && set `"TMP=C:\Users\pdtester\AppData\Local\Temp`" && start `"`" `"$Exe`""
    Start-Process cmd.exe $command -Credential $credential -LoadUserProfile -UseNewEnvironment -WorkingDirectory C:\
    $home2 = "C:\Users\pdtester\AppData\Local\phone-directory"
    $line = Wait-Loaded "$home2\logs\phone-directory.log"
    Check ($line -like "Loaded 201 contacts*") "program works and starts with the sample"
    Check (Test-Path "$home2\data\Phone directory.xlsx") "contacts are in that user's own AppData"
    $owner = (Get-CimInstance Win32_Process -Filter "Name='Phone Directory.exe'" | Invoke-CimMethod -MethodName GetOwner).User
    Check ($owner -eq "pdtester") "it ran as that user"
}

Step "6. Silent removal keeps the contacts" {
    $before = Hashes
    Start-Process "$App\unins000.exe" "/VERYSILENT", "/SUPPRESSMSGBOXES" -Wait
    foreach ($i in 1..40) { if (-not (Entry)) { break }; Start-Sleep -Milliseconds 500 }
    Check (-not (Test-Path $Exe) -and -not (Test-Path "$App\_internal")) "program files removed"
    Check (-not (Test-Path $Desktop) -and -not (Test-Path $Start)) "shortcuts removed"
    Check (-not (Entry)) "no longer listed in Windows settings"
    Check ((Hashes) -eq $before) "every user file is unchanged"
    Check (Test-Path "$App\data (moved to AppData)\mine.csv") "contacts beside the program are kept too"
}

Step "7. Removal with the question answered: keep" {
    Install $New
    $before = Hashes
    Uninstall-Interactive '^Keep my contacts' "uninstall-question"
    Check (-not (Test-Path $Exe)) "program removed"
    Check ((Hashes) -eq $before) "every user file is unchanged"
}

Step "8. Removal with the question answered: delete (Arabic)" {
    Install $New "ar"
    Uninstall-Interactive '^حذف جهات' "uninstall-question-ar"
    Check (-not (Test-Path $User)) "contacts and settings deleted"
    Check (Test-Path $env:LOCALAPPDATA) "nothing else touched"
}

Step "9. Portable zip" {
    $dir = "$env:RUNNER_TEMP\portable"
    Expand-Archive $Zip $dir
    $portable = "$dir\Phone Directory"
    Check (-not (Test-Path "$portable\data")) "zip holds no data folder"
    Check-Licenses $portable
    Check ((Run-App "$portable\Phone Directory.exe") -like "Loaded 201 contacts*") "program runs from the zip"
    Check ((Test-Path "$portable\data") -and -not (Test-Path $Data)) "contacts are beside the program"
    "Name`nMine" | Set-Content "$portable\data\Phone directory.csv" -Encoding utf8
    Remove-Item "$portable\data\Phone directory.xlsx"
    Expand-Archive $Zip $dir -Force
    Check ((Run-App "$portable\Phone Directory.exe") -like "Loaded 1 contacts*") "unpacking over it keeps the contacts"
}

Step "10. Setup wizard screenshots" {
    foreach ($lang in "en", "ar") {
        $p = Start-Process $New "/LANG=$lang" -PassThru; Start-Sleep 6; Shot "setup-$lang"
        Get-Process | Where-Object { $_.Name -like "Phone-Directory-*" } | Stop-Process -Force
    }
    Write-Host "All installer checks passed."
}

if ($Failed) { throw "Failed: $($Failed -join '; ')" }
Write-Host "All installer checks passed."
