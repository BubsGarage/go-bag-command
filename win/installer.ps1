# Go Bag Command @VERSION@ for Windows - installer. Copyright (C) Bub's Garage, GPL-3.0-or-later. No warranty.
#
# In PowerShell or Command Prompt, in the folder this file is in:
#   powershell -ExecutionPolicy Bypass -File gobag-windows-setup.ps1              install, or update
#   ... -DryRun       show what it would do, change nothing
#   ... -Minimal      only Go Bag Command itself, no radio programs
#   ... -Yes          don't ask questions, take the default answer to each
#   ... -AtLogin      also start Go Bag Command when you log in   (undo: -NoLogin)
#   ... -Uninstall    remove Go Bag Command (keeps your logbook and settings)
#   ... -Purge        remove it AND your logbook, settings and backups
#
# For 64-bit Windows 10 (version 2004 or newer) and Windows 11. On Linux use gobag-public-setup.sh, on a Mac gobag-mac-setup.sh.
# (This file is made by win/build_win.py from the same gobag.py the Linux edition uses. The lines at the end starting with #: are the
# program's own files, packed into a zip.)
param([switch]$DryRun, [switch]$Minimal, [switch]$Yes, [switch]$AtLogin, [switch]$NoLogin, [switch]$Uninstall, [switch]$Purge, [switch]$Pause)
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
$Version = '@VERSION@'
$Test = [bool]$env:GOBAG_WIN_TEST
$Me = $PSCommandPath
$UserDir = $env:USERPROFILE
$GB = Join-Path $UserDir 'gobag'
$Cache = Join-Path $UserDir '.cache\gobag'
$Log = Join-Path $UserDir 'gobag-install.log'
$Task = 'Go Bag Command Backup'
$OkList = @(); $SkipList = @(); $FailList = @()

function Say([string]$t) { Write-Host $t }
function Would([string]$t) { Write-Host "  [dry run] would: $t" }
function Ok([string]$t) { $script:OkList += $t; Say "[ok] $t" }
function Skip([string]$t) { $script:SkipList += $t }
function Fail([string]$t) { $script:FailList += $t; Say "[!!] $t" }
function Ask([string]$q, [bool]$def) {
    if ($Yes) { return $def }
    $a = Read-Host ("{0} [{1}]" -f $q, $(if ($def) { 'Y/n' } else { 'y/N' }))
    if ([string]::IsNullOrWhiteSpace($a)) { return $def }
    return $a.Trim().ToLower().StartsWith('y')
}
function Finish([int]$code) {
    if ($Pause) { [void](Read-Host "`nPress Enter to close this window") }
    try { Stop-Transcript | Out-Null } catch { }
    exit $code
}
trap {      # anything unexpected: say what it was and keep the window open
    Say "`n[!!] The installer stopped: $($_.Exception.Message)"
    Say "     At line $($_.InvocationInfo.ScriptLineNumber): $("$($_.InvocationInfo.Line)".Trim())"
    Say "     Nothing is lost: run it again to continue. If it stops again, send $Log to contact@bubs-garage.com."
    Finish 1
}
function Quote([string[]]$a) { ($a | ForEach-Object { if ($_ -match '[\s"]' -or $_ -eq '') { '"' + ($_ -replace '"', '\"') + '"' } else { $_ } }) -join ' ' }
function Run([string]$exe, [string[]]$a, [string]$log) {
    # runs a program quietly, with what it says in a log file. -> its exit code
    New-Item -ItemType Directory -Force (Split-Path $log) | Out-Null
    $p = Start-Process -FilePath $exe -ArgumentList (Quote $a) -NoNewWindow -Wait -PassThru -RedirectStandardOutput $log -RedirectStandardError "$log.err"
    return $p.ExitCode
}
function Tail([string]$log) {
    foreach ($f in @("$log.err", $log)) {
        if ((Test-Path $f) -and (Get-Item $f).Length -gt 0) { Say "  The last lines of ${f}:"; Get-Content $f -Tail 8 | ForEach-Object { Say "    $_" }; return }
    }
}
function Sha([string]$f) { (Get-FileHash -Algorithm SHA256 -LiteralPath $f).Hash.ToLower() }
function Fetch([string]$label, [string]$url, [string]$out, [string]$sum) {
    # downloads a file and checks it. An empty $sum means its author publishes no checksum.
    Say "${label}: downloading $([IO.Path]::GetFileName(([Uri]$url).LocalPath))"
    $curl = Join-Path $env:SystemRoot 'System32\curl.exe'
    if (Test-Path $curl) {
        & $curl -fL --retry 3 --connect-timeout 30 --progress-bar -o $out $url
        if ($LASTEXITCODE -ne 0) { Fail "${label}: the download failed"; return $false }
    } else {
        try { Invoke-WebRequest -UseBasicParsing -Uri $url -OutFile $out } catch { Fail "${label}: the download failed ($($_.Exception.Message))"; return $false }
    }
    if ($sum) {
        if ((Sha $out) -ne $sum.ToLower()) { Fail "${label}: the download does NOT match its checksum, so it was not used"; Remove-Item -Force $out; return $false }
        Say "${label}: checksum matches."
    } else { Say "${label}: downloaded over a secure connection. Its SHA-256 is $(Sha $out)" }
    return $true
}
function Unzip([string]$zip, [string]$to) {
    Add-Type -AssemblyName System.IO.Compression.FileSystem
    if (Test-Path $to) { Remove-Item -Recurse -Force $to }
    New-Item -ItemType Directory -Force $to | Out-Null
    [IO.Compression.ZipFile]::ExtractToDirectory($zip, $to)
}
function Place([string]$from, [string]$to) {
    # swap a program folder in one step
    New-Item -ItemType Directory -Force (Split-Path $to) | Out-Null
    foreach ($try in 1..6) {      # a virus scanner can hold a new file for a moment
        try { if (Test-Path $to) { Remove-Item -Recurse -Force $to }; Move-Item $from $to; return } catch { if ($try -eq 6) { throw }; Start-Sleep 2 }
    }
}
function StopOurs {
    # close Go Bag Command and the programs running from its own folder, so their files can be replaced
    $root = $GB.TrimEnd('\') + '\'
    $n = 0
    foreach ($p in Get-Process) {
        $path = $null
        try { $path = $p.Path } catch { }
        if ($path -and $path.StartsWith($root, [StringComparison]::OrdinalIgnoreCase)) { try { Stop-Process -Id $p.Id -Force; $n++ } catch { } }
    }
    if ($n) { Say "Closed Go Bag Command ($n programs)."; Start-Sleep 2 }
}
function Folder([string]$n) { [Environment]::GetFolderPath($n) }
function Link([string]$n) { $d = Folder $n; if ($d) { Join-Path $d 'Go Bag Command.lnk' } }
function Shortcuts { @((Link 'Desktop'), (Link 'Programs')) | Where-Object { $_ } }
$LoginLink = Link 'Startup'
function StartMenuHas([string]$rx) {
    foreach ($b in @((Folder 'CommonPrograms'), (Folder 'Programs'))) {
        if ($b -and (Get-ChildItem $b -Recurse -Filter *.lnk -ErrorAction SilentlyContinue | Where-Object { $_.BaseName -match $rx -and $_.BaseName -notmatch 'uninstall' })) { return $true }
    }
    return $false
}

if ([Environment]::OSVersion.Platform -ne 'Win32NT' -and -not $Test) { Say 'This is the Windows installer. On Linux use gobag-public-setup.sh, on a Mac gobag-mac-setup.sh.'; exit 1 }
if (-not $Me) { Say 'Please save this file first, then run it with:  powershell -ExecutionPolicy Bypass -File gobag-windows-setup.ps1'; exit 1 }
if (-not $DryRun) { try { Start-Transcript -Path $Log -Append | Out-Null } catch { } }
[Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12

# ---------------------------------------------------------------- uninstall
if ($Uninstall -or $Purge) {
    Say 'Removing Go Bag Command from this account.'
    $gone = @(@(Shortcuts) + $LoginLink | Where-Object { $_ -and (Test-Path $_) })
    foreach ($n in 'python', 'terminal', 'apps', 'bin', 'cwtool', 'docs', '__pycache__', 'gobag.py', 'gobag_win.py', 'gobag_winradio.py', 'gobag_winpics.py', 'winaudio.py', 'macaudio.py', 'radio_ble.py',
        'radio_audio.py', 'sentry_scanner.py', 'sentry_rules.json', 'gobag.ico', 'gobag.cmd', 'oui.txt') {
        $f = Join-Path $GB $n
        if (Test-Path $f) { $gone += $f }
    }
    if ($DryRun) { foreach ($f in $gone) { Would "remove $f" }; Would 'remove the scheduled backup, if there is one' }
    else {
        StopOurs
        try { if (Get-ScheduledTask -TaskName $Task -ErrorAction SilentlyContinue) { Unregister-ScheduledTask -TaskName $Task -Confirm:$false } } catch { }
        foreach ($f in $gone) { try { Remove-Item -Recurse -Force $f } catch { Say "Couldn't remove $f ($($_.Exception.Message))" } }
    }
    if ($Purge) {
        $all = @($GB, (Join-Path $UserDir '.config\gobag'), $Cache, (Join-Path $UserDir '.cache\gobag.log')) + @(Get-ChildItem (Join-Path $UserDir 'Backups') -Filter 'gobag-backup-*.tar.gz' -ErrorAction SilentlyContinue | ForEach-Object { $_.FullName })
        $all = @($all | Where-Object { Test-Path $_ })
        Say 'Purge: also your Go Bag Command logbook, settings and backups:'
        foreach ($f in $all) { Say "  $f" }
        if ($DryRun) { Would 'ask, then remove these' }
        elseif (Ask 'This cannot be undone. Remove them all?' $false) { foreach ($f in $all) { try { Remove-Item -Recurse -Force $f } catch { Say "Couldn't remove $f" } } }
        else { Say 'Left your files alone.' }
    } else { Say "Your logbook, settings and backups were kept (in $GB and $UserDir\.config\gobag). Use -Purge to remove those too." }
    Say 'WSJT-X, Fldigi, SatDump, FreeDV, JS8Call and Mesh Client were left alone: remove them in Windows Settings > Apps if you want.'
    Say 'Done.'
    Finish 0
}
if ($NoLogin) { if ($LoginLink -and (Test-Path $LoginLink)) { Remove-Item $LoginLink }; Say 'Go Bag Command will no longer start at login.'; Finish 0 }

# ---------------------------------------------------------------- what this will do
Say @"

GO BAG COMMAND FOR WINDOWS - installer
---------------------------------------------
This installs Go Bag Command and the radio programs it works with. It needs the internet, and the first
time it can take 20 minutes or more.
Go Bag Command and its own copies of Python, Windows Terminal, Direwolf, Pat, CHIRP and the SDR tools go in
one folder, $GB. They don't change other programs on this computer.
Windows asks for permission ONCE, to install the regular Windows programs you say yes to (WSJT-X, Fldigi,
SatDump, FreeDV, JS8Call) and, if it is missing, Microsoft's Visual C++ runtime, which some of them need.
Each download is checked against a known checksum. Where an author publishes none, this says so.
Go Bag Command collects nothing about you. It only contacts public services
(maps, repeater lists, weather, satellites) when you use a feature that needs them.
Run it again any time to update or add programs.

"@
if ($DryRun) { Say 'DRY RUN: this only shows what would happen. Nothing is installed or changed.' }

# ---------------------------------------------------------------- can this computer do it?
if (-not $Test) {
    $build = [Environment]::OSVersion.Version.Build
    Say "This computer: Windows build $build, $env:PROCESSOR_ARCHITECTURE."
    $arch = if ($env:PROCESSOR_ARCHITEW6432) { $env:PROCESSOR_ARCHITEW6432 } else { $env:PROCESSOR_ARCHITECTURE }
    if ($arch -ne 'AMD64') { Say 'Go Bag Command for Windows needs 64-bit Windows on an Intel or AMD processor.'; Finish 1 }
    if ($env:PROCESSOR_ARCHITEW6432) { Say 'Please run this in the normal (64-bit) PowerShell, not the x86 one.'; Finish 1 }
    if ($build -lt 19041) { Say 'Go Bag Command needs Windows 10 version 2004 or newer. Run Windows Update, then this again.'; Finish 1 }
    if (([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
        Say 'This window is running as administrator. Please open a normal PowerShell window instead: the shortcut and files belong to your own account, and this asks for permission itself when it needs it.'
        if (-not $DryRun) { Finish 1 }
    }
    $free = [math]::Round((Get-PSDrive -Name $UserDir.Substring(0, 1)).Free / 1GB, 1)
    if ($free -lt 5) { Say "Only $free GB free. This needs about 5 GB. Free some space and run it again."; if (-not $DryRun) { Finish 1 } }
}

$Tmp = "$GB\setup-temp"      # on the same disk as the program folder, so finished parts can be moved into place
if ((Test-Path $Tmp) -and -not $DryRun) { Remove-Item -Recurse -Force $Tmp }
if (-not $DryRun) { foreach ($d in $Tmp, $Cache, "$GB\bin", "$GB\apps", "$GB\docs") { New-Item -ItemType Directory -Force $d | Out-Null } }
$PyDir = Join-Path $GB 'python'; $Py = Join-Path $PyDir 'python.exe'

function Part([string]$n) { Say "`n== $n" }
function Portable([string]$label, [string]$stamp, [string]$dir, [string]$url, [string]$sum, [string]$inner) {
    # a program that needs no installer: downloaded, checked and put in our own folder. $inner = the folder inside the zip to use
    $mark = Join-Path $dir '.gobag-version'
    if ((Test-Path $mark) -and (Get-Content $mark -First 1) -eq $stamp) { Ok "$label (already installed)"; return $true }
    if ($DryRun) { Would "download $label from $url, check its checksum, and put it in $dir"; return $true }
    $z = Join-Path $Tmp 'part.zip'; $x = Join-Path $Tmp 'part'
    if (-not (Fetch $label $url $z $sum)) { return $false }
    try {
        Unzip $z $x
        $from = if ($inner) { (Get-Item (Join-Path $x $inner) | Select-Object -First 1).FullName } else { $x }
        Place $from $dir
        Set-Content -Path $mark -Value $stamp -Encoding ASCII
        Ok $label
        return $true
    } catch { Fail "${label}: couldn't unpack it ($($_.Exception.Message))"; return $false }
}

# ---------------------------------------------------------------- Python
Part '1. Python and Go Bag Command''s own parts'
$PyVer = '3.13.18+20261215'
$PyUrl = 'https://github.com/astral-sh/python-build-standalone/releases/download/20261215/cpython-3.13.18%2B20261215-x86_64-pc-windows-msvc-install_only_stripped.tar.gz'
$PySha = '8eeb270d51cc9cd544cb6c314719f170b251859b61016ec7915494d016ef5932'
if (-not $DryRun) { StopOurs }
$mark = Join-Path $PyDir '.gobag-version'
$SondeYes = $false
if ($DryRun) { Would "download Python $PyVer into $PyDir (a private copy)"; Would 'add bleak, sounddevice, pyserial, numpy, pillow, psutil, windows-curses, tzdata and onnxruntime to it' }
else {
    if (-not ((Test-Path $mark) -and (Get-Content $mark -First 1) -eq $PyVer)) {
        if (-not (Fetch 'Python' $PyUrl "$Tmp\py.tgz" $PySha)) { Say 'Go Bag Command can''t run without Python. Check the internet connection and run this again.'; Finish 1 }
        New-Item -ItemType Directory -Force "$Tmp\py" | Out-Null
        if ((Run "$env:SystemRoot\System32\tar.exe" @('-xzf', "$Tmp\py.tgz", '-C', "$Tmp\py") "$Cache\python-unpack.log") -ne 0) { Tail "$Cache\python-unpack.log"; Say 'Python didn''t unpack. Stopping.'; Finish 1 }
        Place "$Tmp\py\python" $PyDir
        Set-Content -Path $mark -Value $PyVer -Encoding ASCII
    }
    Say 'Adding Bluetooth, sound, serial port and screen parts (a few minutes the first time)...'
    $rc = Run $Py @('-m', 'pip', 'install', '--quiet', '--disable-pip-version-check', '--no-warn-script-location', '--only-binary=:all:', '--upgrade', 'windows-curses', 'bleak', 'sounddevice', 'pyserial', 'numpy', 'pillow', 'psutil', 'tzdata') "$Cache\python-parts.log"
    if ($rc -ne 0) { Tail "$Cache\python-parts.log"; Fail 'Python parts: pip had a problem' } else { Ok 'Python and its parts' }
    if ((Run $Py @('-c', 'import curses, ssl, psutil') "$Cache\python-check.log") -ne 0) { Tail "$Cache\python-check.log"; Say 'The screens can''t run without these parts. Check the internet connection and run this again.'; Finish 1 }
}

# ---------------------------------------------------------------- Windows Terminal
Part '2. Windows Terminal (the window and tabs)'
$t = "$GB\terminal"
if (Portable 'Windows Terminal' '1.24.11911.0' $t 'https://github.com/microsoft/terminal/releases/download/v1.24.11911.0/Microsoft.WindowsTerminal_1.24.11911.0_x64.zip' '7691efeb71c8dd0b95536c84e366fa4cf809a42c534912f9cefa1056534383bd' 'terminal-*') {
    if (-not $DryRun) { New-Item -ItemType File -Force "$t\.portable" | Out-Null }      # keeps its settings here, apart from any other copy
}

if (-not $Minimal) {
    Part '3. SDR tools, Direwolf (APRS and packet), Pat (Winlink)'
    [void](Portable 'RTL-SDR tools' '1.3.6' "$GB\apps\rtl-sdr" 'https://github.com/rtlsdrblog/rtl-sdr-blog/releases/download/v1.3.6/Release.zip' 'a331691535fc99cfe21bc83b825c7b03f9f71022f93bc3f85254eb1d49fa77ab' 'x64')
    [void](Portable 'Direwolf' '1.8.1' "$GB\apps\direwolf" 'https://github.com/wb2osz/direwolf/releases/download/1.8.1/direwolf-1.8.1-a231971_x86_64.zip' '5389257646882f8c86cf598c1d403fd3400fa915ca70b1843cd61cc43656a1fa' 'direwolf-*')
    if (Portable 'Pat' '1.1.0' "$GB\apps\pat" 'https://github.com/la5nta/pat/releases/download/v1.1.0/pat_1.1.0_windows_i386.zip' 'b5854b1bc6dc8341b2ee8d5648e8a5990d1bf6d3a4c729df6ba8ce4145b373e0' 'pat_*') {
        if (-not $DryRun) { Copy-Item "$GB\apps\pat\pat.exe" "$GB\bin\pat.exe" -Force }
    }

    # ------------------------------------------------------------ regular Windows programs, all with one permission question
    Part '4. Digital mode and satellite programs'
    $Queue = @()
    function Wanted([string]$label, [string]$rx, [string]$url, [string]$sum, [string]$switches, [string]$question) {
        if (-not $Test -and (StartMenuHas $rx)) { Ok "$label (already installed)"; return }
        if ($DryRun) { Would "ask whether to install $label (default yes), from $url"; return }
        if (-not (Ask $question $true)) { Skip "$label - run this installer again to add it"; return }
        $f = Join-Path $Tmp ([IO.Path]::GetFileName(([Uri]$url).LocalPath))
        if (Fetch $label $url $f $sum) { $script:Queue += @{ Name = $label; File = $f; Switches = $switches; Sum = $sum } }
    }
    if ($DryRun) { Would 'install Microsoft''s Visual C++ runtime, if it is missing (checking Microsoft''s signature on it)' }
    elseif (-not $Test -and -not ((Test-Path "$env:SystemRoot\System32\msvcp140.dll") -and (Test-Path "$env:SystemRoot\System32\vcruntime140_1.dll"))) {
        $f = "$Tmp\vc_redist.x64.exe"
        if (Fetch 'Visual C++ runtime' 'https://aka.ms/vs/17/release/vc_redist.x64.exe' $f '') {
            $sig = Get-AuthenticodeSignature $f
            if ($sig.Status -eq 'Valid' -and $sig.SignerCertificate.Subject -match 'O=Microsoft Corporation') { $Queue += @{ Name = 'Visual C++ runtime'; File = $f; Switches = '/install /quiet /norestart'; Sum = (Sha $f) } }
            else { Fail 'Visual C++ runtime: not signed by Microsoft, so it was not used' }
        }
    }
    Wanted 'WSJT-X' '^wsjt' 'https://github.com/WSJTX/wsjtx/releases/download/v3.0.2/wsjtx-3.0.2-win64.exe' '4d3a5ee72652abe4dc4d74b1e15ea4d96cb4af5b519d8d93139cf9a5e0ebe414' '/S' 'Install WSJT-X? Go Bag Command''s own FT8, FT4 and WSPR screens need its decoders.'
    Wanted 'Fldigi' '^fldigi' 'https://www.w1hkj.org/files/fldigi/fldigi-4.2.13_setup.exe' 'e923e55f8c3a7dfa323e1b6b532779bae95b48bc49ba562c1213d2311042dd6d' '/S' 'Install Fldigi (PSK31, RTTY, Olivia and many more)?'
    Wanted 'SatDump' '^satdump' 'https://github.com/SatDump/SatDump/releases/download/1.2.2/SatDump-Windows_x64_Installer.exe' '4724ddb12610017b0dbe105deb3546dbdd9a7f3e96050ac82c7a52eea8144257' '/S' 'Install SatDump (weather-satellite decoding)?'
    Wanted 'FreeDV' '^freedv' 'https://github.com/drowe67/freedv-gui/releases/download/v3.0.0/FreeDV-3.0.0-windows-x86_64.exe' '804aa3d6da6b902c873e813d8c51ecc595fe854159532c50ae23ccce51b359dc' '/S' 'Install FreeDV (digital voice on HF)?'
    Wanted 'JS8Call' '^js8call' 'https://github.com/JS8Call-improved/JS8Call-improved/releases/download/v3.0.3/JS8Call-3.0.3-installer.exe' 'affdfabb91d2aa59cb81d6859679cb19e09c18ac00ea1ce9ae0e2730a5a00285' '/VERYSILENT /SUPPRESSMSGBOXES /NORESTART' 'Install JS8Call (keyboard messaging)?'
    if ($Queue.Count -and -not $Test) {
        Say "`nWindows now asks for permission once, to install: $(($Queue | ForEach-Object { $_.Name }) -join ', ')."
        # The part that runs with permission checks every file again just before starting it, then writes down how each one went.
        $res = "$Tmp\results.txt"
        $esc = { param($t) "'" + ($t -replace "'", "''") + "'" }
        $sb = 'function Add-One($n, $f, $w, $s) { $c = ''changed''; if ((Get-FileHash -LiteralPath $f).Hash -eq $s) { $c = (Start-Process $f $w -Wait -PassThru).ExitCode }; Add-Content -LiteralPath ' + (& $esc $res) + ' ($n + ''='' + $c) }'
        foreach ($q in $Queue) { $sb += "`nAdd-One " + ((& $esc $q.Name), (& $esc $q.File), (& $esc $q.Switches), (& $esc $q.Sum) -join ' ') }
        $enc = [Convert]::ToBase64String([Text.Encoding]::Unicode.GetBytes($sb))
        try { Start-Process powershell.exe -Verb RunAs -Wait -WindowStyle Hidden -ArgumentList '-NoProfile', '-ExecutionPolicy', 'Bypass', '-EncodedCommand', $enc } catch { Say 'Permission was not given, so those programs were not installed.' }
        $got = @{}
        if (Test-Path $res) { foreach ($l in Get-Content $res) { $k, $v = $l -split '=', 2; $got[$k] = $v } }
        foreach ($q in $Queue) {
            if ($got[$q.Name] -in '0', '3010', '1638') { Ok $q.Name }
            elseif ($got.ContainsKey($q.Name)) { Fail "$($q.Name): its installer reported a problem ($($got[$q.Name]))" }
            else { Skip "$($q.Name) (not installed: permission was not given)" }
        }
    }

    if (Test-Path "$GB\bin\sonde\rs41mod.exe") { $SondeYes = $true }
    elseif ($DryRun) { Would 'ask whether to add the weather balloon decoder (RS by rs1729, included in this installer; default yes)' }
    elseif (Ask 'Install the weather balloon decoder, to hear weather balloons off the air with an RTL-SDR (no internet needed)?' $true) { $SondeYes = $true }
    else { Skip 'Weather balloon decoder - run this installer again to add it' }

    Part '5. Mesh radio programs'
    if (-not $Test -and (StartMenuHas 'mesh-?client')) { Ok 'Mesh Client (already installed)' }
    elseif ($DryRun) { Would 'ask whether to install Mesh Client from github.com/Colorado-Mesh/mesh-client (default yes)' }
    elseif (Ask 'Install Mesh Client (Meshtastic, MeshCore and Reticulum radios in one app)?' $true) {
        $f = "$Tmp\mesh-client-setup.exe"
        if (Fetch 'Mesh Client' 'https://github.com/Colorado-Mesh/mesh-client/releases/download/v6.18.0/Mesh-client-Setup-6.18.0.exe' $f '2b9fc7ef32fb662b12ec694d59bb197dda85bc78a1aac989db33592e023f8190') {
            Say 'Mesh Client: installing...'
            try { $p = Start-Process -FilePath $f -ArgumentList '/S' -Wait -PassThru; if ($p.ExitCode -eq 0) { Ok 'Mesh Client' } else { Fail "Mesh Client: its installer reported a problem ($($p.ExitCode))" } } catch { Fail "Mesh Client: $($_.Exception.Message)" }
        }
    } else { Skip 'Mesh Client - run this installer again to add it' }
    if (Test-Path "$GB\apps\meshcore\.gobag-version") { Ok 'MeshCore (already installed)' }
    elseif ($DryRun) { Would 'ask whether to install the official MeshCore app from files.liamcottle.net (default yes; its author publishes no checksum)' }
    elseif (Ask 'Install the official MeshCore app (messaging for MeshCore radios)? Its author publishes no checksum, so this relies on the secure connection to his site.' $true) {
        [void](Portable 'MeshCore' '1.52.0' "$GB\apps\meshcore" 'https://files.liamcottle.net/MeshCore/v1.52.0/MeshCore-v1.52.0-windows-x64.zip' '' '')
        $exe = Get-ChildItem "$GB\apps\meshcore" -Recurse -Filter *.exe -ErrorAction SilentlyContinue | Where-Object { $_.Name -match 'meshcore' } | Select-Object -First 1
        if ((Test-Path "$GB\apps\meshcore") -and -not $exe) { Fail 'MeshCore: its program wasn''t in the download'; Remove-Item -Recurse -Force "$GB\apps\meshcore" }
    } else { Skip 'MeshCore - run this installer again to add it' }

    Part '6. CHIRP (programs your radios)'
    $chirpCommit = '5dc7856b464f1637ba6f51a8a875c2427841c59b'
    $lib = "$GB\apps\chirp\lib"; $mark = "$GB\apps\chirp\.gobag-version"
    if (Test-Path "${env:ProgramFiles(x86)}\CHIRP\chirpwx.exe") { Ok 'CHIRP (using the one you already have)' }
    elseif ((Test-Path $mark) -and (Get-Content $mark -First 1) -eq $chirpCommit) { Ok 'CHIRP (already installed)' }
    elseif ($DryRun) { Would "install CHIRP from its source at github.com/kk7ds/chirp, with wxPython, in $GB\apps\chirp" }
    else {
        Say 'CHIRP: installing (a few minutes)...'
        if (Test-Path "$GB\apps\chirp") { Remove-Item -Recurse -Force "$GB\apps\chirp" }
        New-Item -ItemType Directory -Force $lib | Out-Null
        if ((Run $Py @('-m', 'pip', 'install', '--quiet', '--disable-pip-version-check', '--target', $lib, 'wxPython', 'yattag', "https://github.com/kk7ds/chirp/archive/$chirpCommit.zip") "$Cache\chirp-install.log") -eq 0) {
            Set-Content -Path $mark -Value $chirpCommit -Encoding ASCII; Ok 'CHIRP'
        } else { Tail "$Cache\chirp-install.log"; Fail 'CHIRP: the install didn''t finish. The Windows installer on chirpmyradio.com works too, and Go Bag Command finds it' }
    }

    Part '7. CW Station'
    # The decoder and rig engine from "ZBM2 CW Tool" by Deric Knight (KO6EJV), MIT license.
    $cwv = '@CW_VERSION@'; $cwd = "$GB\cwtool"; $mark = "$cwd\.gobag-version"
    if ($DryRun) { Would "download ZBM2 CW Tool $cwv (github.com/ko6ejv/zbm2-cw-tool, MIT license) and onnxruntime for its decoder" }
    else {
        $good = (Test-Path $mark) -and (Get-Content $mark -First 1) -eq $cwv
        if (-not $good -and (Fetch 'CW Station' "https://github.com/ko6ejv/zbm2-cw-tool/archive/refs/tags/v$cwv.tar.gz" "$Tmp\cw.tgz" '@CW_SHA256@')) {
            New-Item -ItemType Directory -Force "$Tmp\cw" | Out-Null
            if ((Run "$env:SystemRoot\System32\tar.exe" @('-xzf', "$Tmp\cw.tgz", '-C', "$Tmp\cw") "$Cache\cw-unpack.log") -eq 0) {
                Place (Get-Item "$Tmp\cw\zbm2-cw-tool-*" | Select-Object -First 1).FullName $cwd
                Set-Content -Path $mark -Value $cwv -Encoding ASCII; $good = $true
            } else { Tail "$Cache\cw-unpack.log"; Fail 'CW Station: couldn''t unpack it' }
        }
        if ($good) {
            if ((Run $Py @('-m', 'pip', 'install', '--quiet', '--disable-pip-version-check', '--no-warn-script-location', '--only-binary=:all:', 'onnxruntime') "$Cache\cw-parts.log") -eq 0) { Ok 'CW Station' }
            else { Tail "$Cache\cw-parts.log"; Fail 'CW Station: its decoder part (onnxruntime) didn''t install' }
        }
    }

    Part '8. Offline library (kiwix)'
    if (Test-Path "$GB\bin\kiwix-serve.exe") { Ok 'Offline library (already installed)' }
    elseif ($DryRun) { Would 'download kiwix-tools (the offline library server) from download.kiwix.org' }
    else {
        $curl = "$env:SystemRoot\System32\curl.exe"
        $z = "$Tmp\kiwix.zip"; $done = $false
        foreach ($n in 'kiwix-tools_win-x86_64.zip', 'kiwix-tools_win-i686.zip') {
            & $curl -fsL --connect-timeout 30 -o $z "https://download.kiwix.org/release/kiwix-tools/$n"
            if ($LASTEXITCODE -eq 0) {
                try {
                    Unzip $z "$Tmp\kiwix"
                    $k = Get-ChildItem "$Tmp\kiwix" -Recurse -Filter kiwix-serve.exe | Select-Object -First 1
                    if ($k) { Copy-Item (Join-Path $k.DirectoryName '*') "$GB\bin" -Force; $done = $true; Say "kiwix-tools: downloaded over a secure connection. Its SHA-256 is $(Sha $z)"; break }
                } catch { }
            }
        }
        if ($done) { Ok 'Offline library' } else { Skip 'Offline library (kiwix-tools for Windows couldn''t be downloaded)' }
    }
} else { Skip 'radio programs and offline library (you chose -Minimal)' }

# ---------------------------------------------------------------- Go Bag Command itself
Part '9. Go Bag Command'
if ($DryRun) {
    Would "put the program in $GB, with a shortcut on the Desktop and in the Start Menu"
    Would 'download the US map data (about 30 MB), the satellite list, and the public list of Wi-Fi makers'
    Finish 0
}
StopOurs
$b64 = New-Object Text.StringBuilder
foreach ($l in [IO.File]::ReadAllLines($Me)) { if ($l.StartsWith('#:')) { [void]$b64.Append($l.Substring(2).Trim()) } }
[IO.File]::WriteAllBytes("$Tmp\files.zip", [Convert]::FromBase64String($b64.ToString()))
if ((Sha "$Tmp\files.zip") -ne '@PAYLOAD_SHA@') { Say 'This installer file is damaged. Download it again.'; Finish 1 }
Unzip "$Tmp\files.zip" "$Tmp\files"
$S = "$Tmp\files"
foreach ($n in 'gobag.py', 'gobag_win.py', 'gobag_winradio.py', 'gobag_winpics.py', 'winaudio.py', 'macaudio.py', 'radio_ble.py', 'radio_audio.py', 'sentry_scanner.py', 'sentry_rules.json', 'gobag.ico') { Copy-Item "$S\$n" "$GB\$n" -Force }
Copy-Item "$S\docs\*" "$GB\docs" -Force
Copy-Item "$S\gen_ft8.exe" "$GB\bin\gen_ft8.exe" -Force
if ($SondeYes) { New-Item -ItemType Directory -Force "$GB\bin\sonde" | Out-Null; Copy-Item "$S\sonde\*" "$GB\bin\sonde" -Force; Ok 'Weather balloon decoder' }
if (Test-Path "$GB\apps\chirp\lib") { Copy-Item "$S\run-chirp.py" "$GB\apps\chirp\run-chirp.py" -Force }
if (Test-Path "$GB\terminal\.portable") {      # your own changes to the terminal's settings are kept
    New-Item -ItemType Directory -Force "$GB\terminal\settings" | Out-Null
    if (-not (Test-Path "$GB\terminal\settings\settings.json")) { Copy-Item "$S\terminal-settings.json" "$GB\terminal\settings\settings.json" }
}
foreach ($n in 'repeaters.txt', 'sats.txt') { if (-not (Test-Path "$GB\$n")) { Copy-Item "$S\starter\$n" "$GB\$n" } }
if (-not (Test-Path "$GB\plugins")) { Copy-Item "$S\starter\plugins" "$GB\plugins" -Recurse }
$cmd = @'
@echo off
rem  gobag  |  gobag doctor  |  gobag gps COM5  |  gobag --reset-password
set PYTHONUTF8=1
if "%~1"=="" goto window
if /i "%~1"=="doctor" goto tool
if /i "%~1"=="gps" goto tool
"%~dp0python\python.exe" -X utf8 "%~dp0gobag.py" %*
goto :eof
:tool
"%~dp0python\python.exe" -X utf8 "%~dp0gobag_win.py" %*
goto :eof
:window
start "" "%~dp0python\pythonw.exe" -X utf8 "%~dp0gobag_win.py" open
'@
[IO.File]::WriteAllText("$GB\gobag.cmd", ($cmd -replace "`r?`n", "`r`n") + "`r`n", [Text.Encoding]::ASCII)
if (-not $Test) {
    $sh = New-Object -ComObject WScript.Shell
    $links = @(Shortcuts); if ($AtLogin) { $links += $LoginLink }
    foreach ($l in $links) {
        $k = $sh.CreateShortcut($l)
        $k.TargetPath = "$PyDir\pythonw.exe"; $k.Arguments = "-X utf8 `"$GB\gobag_win.py`" open"; $k.WorkingDirectory = $UserDir
        $k.IconLocation = "$GB\gobag.ico"; $k.Description = 'Go Bag Command'
        $k.Save()
    }
}
Ok "Go Bag Command $Version"
$env:PYTHONUTF8 = '1'
if (-not (Test-Path "$GB\oui.txt")) {
    & "$env:SystemRoot\System32\curl.exe" -fsL --connect-timeout 30 -m 120 -A 'Mozilla/5.0 (Windows NT 10.0; Win64; x64)' -o "$Tmp\oui.txt" 'https://standards-oui.ieee.org/oui/oui.txt'
    if ($LASTEXITCODE -eq 0 -and (Select-String -Path "$Tmp\oui.txt" -SimpleMatch '(hex)' -Quiet)) { Move-Item "$Tmp\oui.txt" "$GB\oui.txt" } else { Skip 'Wi-Fi maker names (the IEEE list didn''t download)' }
}
Say 'Maps: checking US map data (about 30 MB, downloaded the first time only)...'
$bad = $false
foreach ($try in 1, 2, 3) {      # the map servers are sometimes busy: what arrived is kept, and only a complete set stops the retries
    $rc = Run $Py @('-X', 'utf8', "$GB\gobag.py", '--build-mapdata', '--if-missing') "$Cache\maps.log"
    $m = (Get-Content "$Cache\maps.log" -Tail 1 -Encoding UTF8); Say "$m"
    $bad = $rc -ne 0 -or "$m" -match 'not available|couldn''t download'
    if (-not $bad) { break }
    if ($try -lt 3) { Say 'Trying the missing map parts again in 20 seconds...'; Start-Sleep 20 }
}
if ($bad) { Fail 'Map data: some parts didn''t download (run this installer again later to get them)' }
$sat = @'
import os, sys
sys.path.insert(0, sys.argv[1])
src = open(sys.argv[1] + "/gobag.py", encoding="utf-8").read().replace('if __name__ == "__main__":', "if False:")
sys.argv = ["x"]
exec(src)
try:
    r = fetch_tle()
    print("Satellite data: %d satellites ready." % r["n"] if r["n"] else "Satellite data: not downloaded now. Press U inside the screen later.")
except Exception as ex:
    print("Satellite data: could not download now (%s). Press U inside the screen later." % ex)
'@
[IO.File]::WriteAllText("$Tmp\sat.py", $sat, [Text.Encoding]::ASCII)
[void](Run $Py @('-X', 'utf8', "$Tmp\sat.py", ($GB -replace '\\', '/')) "$Cache\sats.log")
Get-Content "$Cache\sats.log" -Tail 1 | ForEach-Object { Say $_ }

# ---------------------------------------------------------------- the RTL-SDR's driver
if (-not $Minimal -and -not $Test) {
    $sdr = @(Get-PnpDevice -PresentOnly -ErrorAction SilentlyContinue | Where-Object { $_.InstanceId -match 'VID_0BDA&PID_283[28]' })
    $need = @($sdr | Where-Object { $_.InstanceId -match 'MI_00' -and $_.Service -ne 'WinUSB' }).Count -gt 0
    if (-not (Test-Path "$GB\apps\zadig\zadig.exe")) {
        New-Item -ItemType Directory -Force "$GB\apps\zadig" | Out-Null
        if (-not (Fetch 'Zadig (RTL-SDR driver tool)' 'https://github.com/pbatard/libwdi/releases/download/v1.5.1/zadig-2.9.exe' "$GB\apps\zadig\zadig.exe" '4ecaa95df3da3621486a043aef8b3050b8bafe7c901402871e816229ef82039b')) { $need = $false }
    }
    if ($need) {
        Say @"

Your RTL-SDR still has Windows' TV driver. Go Bag Command needs the WinUSB driver instead, a one-time change made with a small tool, Zadig:
  1. In Zadig: Options > List All Devices.
  2. Pick  Bulk-In, Interface (Interface 0)  or  RTL2838UHIDIR  from the list. Nothing else!
  3. Make sure the box on the right of the green arrow says WinUSB, then press Replace Driver (or Install Driver) and wait.
"@
        if (Ask 'Open Zadig now?' $true) { try { Start-Process "$GB\apps\zadig\zadig.exe" -Wait } catch { Say 'Zadig didn''t open. It is in gobag\apps\zadig.' } }
    } elseif (-not $sdr.Count) { Say "`nNo RTL-SDR is plugged in now. When you plug one in for the first time, it needs a one-time driver step: see `"RTL-SDR driver`" in $GB\docs\README.md" }
    if (Get-PnpDevice -PresentOnly -ErrorAction SilentlyContinue | Where-Object { $_.InstanceId -match 'VID_1546' -and $_.Class -eq 'Sensor' }) {
        Say "`nYour u-blox GPS is using Windows' location-sensor driver, so it has no COM port. See `"GPS`" in $GB\docs\README.md for the change."
    }
}

try { Remove-Item -Recurse -Force $Tmp } catch { }
Say "`n=============== WHAT HAPPENED ==============="
if ($OkList.Count) { Say 'Ready:'; $OkList | ForEach-Object { Say "  [ok] $_" } }
if ($SkipList.Count) { Say 'Skipped:'; $SkipList | ForEach-Object { Say "  [--] $_" } }
if ($FailList.Count) { Say 'Didn''t work (everything else still does):'; $FailList | ForEach-Object { Say "  [!!] $_" } }
Say @"

Done. Open "Go Bag Command" from the Desktop or the Start Menu.
If Windows Firewall asks about Python or Direwolf, Cancel is fine: only programs on this computer need them.
To check what works on this computer:  $GB\gobag doctor
This log: $Log
"@
Finish 0
@PAYLOAD@
