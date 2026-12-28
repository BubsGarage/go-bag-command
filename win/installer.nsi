; SPDX-License-Identifier: GPL-3.0-or-later
; Wraps gobag-windows-setup.ps1 in a program you can double-click. It holds that one script, starts it in a normal PowerShell window and waits.
; Made by build_win.py when NSIS is installed (sudo apt install nsis). The same options work:  GoBagCommand-Setup.exe -DryRun
Unicode true
Target amd64-unicode
!include FileFunc.nsh
Name "Go Bag Command"
OutFile "${OUT}"
Icon "${ICON}"
RequestExecutionLevel user
SilentInstall silent
SetCompressor /SOLID lzma
VIProductVersion "${VERSION}.0"
VIAddVersionKey "ProductName" "Go Bag Command"
VIAddVersionKey "ProductVersion" "${VERSION}"
VIAddVersionKey "FileVersion" "${VERSION}"
VIAddVersionKey "FileDescription" "Go Bag Command installer"
VIAddVersionKey "CompanyName" "Bub's Garage"
VIAddVersionKey "LegalCopyright" "GPL-3.0-or-later"

Section
  InitPluginsDir
  File "/oname=$PLUGINSDIR\gobag-windows-setup.ps1" "${PS1}"
  ${GetParameters} $1
  ClearErrors
  ExecWait '"$SYSDIR\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -ExecutionPolicy Bypass -File "$PLUGINSDIR\gobag-windows-setup.ps1" -Pause $1' $0
  IfErrors 0 started
    MessageBox MB_OK|MB_ICONSTOP "Windows PowerShell didn't start, so nothing was installed."
    SetErrorLevel 1
    Quit
  started:
  SetErrorLevel $0
SectionEnd
