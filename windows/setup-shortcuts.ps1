# SPDX-License-Identifier: MIT
# Copyright (c) 2026 orfixe and the Fling port contributors
# Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
# Standalone Fling (Fling.exe from the release zip): Start menu shortcut + `fling` command.
# Run from the unpacked FlingPort folder; `-Remove` takes them away again.
param([switch]$Remove)
$ErrorActionPreference = 'Stop'
$Here = $PSScriptRoot
$Exe = Join-Path $Here 'Fling.exe'
$Lnk = Join-Path ([Environment]::GetFolderPath('Programs')) 'FlingPort.lnk'
$OldLnk = Join-Path ([Environment]::GetFolderPath('Programs')) 'Fling.lnk'      # the name until 0.8.8
$SendTo = Join-Path ([Environment]::GetFolderPath('SendTo')) 'FlingPort - TV.lnk'
$Bin = Join-Path $env:LOCALAPPDATA 'Fling\bin'

# The user's PATH as it is written, %VARIABLES% included: [Environment]::GetEnvironmentVariable expands
# them, and writing that back would fix them for good.
function Get-UserPath($Key = 'Environment') {
  $k = [Microsoft.Win32.Registry]::CurrentUser.OpenSubKey($Key)
  if (-not $k) { return '' }
  try { [string]$k.GetValue('Path', '', 'DoNotExpandEnvironmentNames') } finally { $k.Close() }
}
function Set-UserPath($value, $Key = 'Environment') {
  $k = [Microsoft.Win32.Registry]::CurrentUser.CreateSubKey($Key)
  try { $k.SetValue('Path', [string]$value, 'ExpandString') } finally { $k.Close() }
  if ($Key -eq 'Environment') { [Environment]::SetEnvironmentVariable('FlingPathChanged', $null, 'User') }  # tells Windows
}

if ($Remove) {
  Remove-Item $Lnk, $OldLnk, $SendTo -Force -ErrorAction SilentlyContinue
  Remove-Item 'HKCU:\Software\Classes\SystemFileAssociations\.apk\shell\FlingInstallApk' -Recurse -Force -ErrorAction SilentlyContinue
  # "Cast to TV with FlingPort" (desktop\fling_explorer.py), whatever file types it was switched on for
  foreach ($t in Get-ChildItem 'HKCU:\Software\Classes\SystemFileAssociations' -ErrorAction SilentlyContinue) {
    $verb = "$($t.PSPath)\shell\FlingPortCast"
    if (-not (Test-Path -LiteralPath $verb)) { continue }
    Remove-Item -LiteralPath $verb -Recurse -Force -ErrorAction SilentlyContinue
    foreach ($left in "$($t.PSPath)\shell", $t.PSPath) {      # made for this line only
      $k = Get-Item -LiteralPath $left -ErrorAction SilentlyContinue
      if ($k -and $k.SubKeyCount -eq 0 -and $k.ValueCount -eq 0) { Remove-Item -LiteralPath $left -Force -ErrorAction SilentlyContinue }
    }
  }
  Remove-ItemProperty 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved\Run' -Name Fling -ErrorAction SilentlyContinue
  Remove-Item $Bin -Recurse -Force -ErrorAction SilentlyContinue
  Set-UserPath ((((Get-UserPath) -split ';') | Where-Object { $_ -and $_ -ne $Bin }) -join ';')
  Remove-ItemProperty 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Run' -Name Fling -ErrorAction SilentlyContinue
  Write-Host 'Shortcuts removed. Delete this folder to remove FlingPort completely.'
  return
}
if (-not (Test-Path $Exe)) { throw "Fling.exe not found next to this script ($Here)" }

Remove-Item $OldLnk -Force -ErrorAction SilentlyContinue
$sh = New-Object -ComObject WScript.Shell
$s = $sh.CreateShortcut($Lnk)
$s.TargetPath = $Exe; $s.Arguments = 'show'; $s.WorkingDirectory = $Here
$s.IconLocation = "$Exe,0"; $s.Description = 'FlingPort - cast to Chromecast / Google TV and control the TV'
$s.Save()
# Explorer: Send to -> "FlingPort - TV" (fling send: installs APKs, plays media, copies the rest)
$s = $sh.CreateShortcut($SendTo)
$s.TargetPath = $Exe; $s.Arguments = 'send'; $s.WorkingDirectory = $Here; $s.IconLocation = "$Exe,0"
$s.Save()

# Explorer: right-click an .apk -> "Install on TV (FlingPort)" (fling install-apk)
$apkKey = 'HKCU:\Software\Classes\SystemFileAssociations\.apk\shell\FlingInstallApk'
$apkTitle = if ((Get-Culture).TwoLetterISOLanguageName -eq 'ru') { ((-join [char[]](0x423,0x441,0x442,0x430,0x43D,0x43E,0x432,0x438,0x442,0x44C,0x20,0x43D,0x430,0x20,0x422,0x412)) + ' (FlingPort)') } else { 'Install on TV (FlingPort)' }
New-Item -Path "$apkKey\command" -Force | Out-Null
Set-ItemProperty -Path $apkKey -Name 'MUIVerb' -Value $apkTitle
Set-ItemProperty -Path $apkKey -Name 'Icon' -Value "$Exe,0"
Set-Item -Path "$apkKey\command" -Value "`"$Exe`" install-apk `"%1`""

New-Item -ItemType Directory -Force -Path $Bin | Out-Null
# The .cmd stays ASCII. The real path lives in a UTF-8 script, so a Cyrillic profile name still works.
$run = Join-Path $Bin 'fling-run.ps1'
$exeLit = $Exe.Replace("'", "''")
# Quote each argument (Start-Process doesn't), and skip -ArgumentList when there are none:
# Windows PowerShell 5.1 rejects an empty -ArgumentList, which broke a plain `fling`.
$runBody = @'
$a = @($args | ForEach-Object { '"' + $_ + '"' })
if ($a.Count) { Start-Process -FilePath '__EXE__' -ArgumentList $a } else { Start-Process -FilePath '__EXE__' }
'@
[IO.File]::WriteAllText($run, $runBody.Replace('__EXE__', $exeLit), [Text.UTF8Encoding]::new($true))
"@echo off`r`npowershell -NoProfile -ExecutionPolicy Bypass -File `"%~dp0fling-run.ps1`" %*`r`n" | Set-Content -Encoding ascii (Join-Path $Bin 'fling.cmd')
$p = Get-UserPath
if (-not (($p -split ';') -contains $Bin)) {
  Set-UserPath (($p, $Bin) -join ';').TrimStart(';')
}
Write-Host "Start menu: FlingPort  -  command: fling (new terminals)"
Start-Process $Exe -ArgumentList 'show'
