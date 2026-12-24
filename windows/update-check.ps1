<#
.SYNOPSIS
  Proves on a throwaway Windows (GitHub's machine) that the last released FlingPort updates itself to this one:
  the released version's own updater, guard and setup do all the work, FlingPort is only started and watched.
  The download breaks three times on the way; the settings, scenes and pairings must be there afterwards, and one FlingPort.
.DESCRIPTION
  Both versions are built with build.ps1 -Official, signed with a key made here (the release key is never in CI).
  A stand-in for api.github.com and github.com on this machine (update_check_server.py, hosts file, a certificate
  of its own) offers this version with a list written by release.ps1's own lines.
  It installs FlingPort, changes the hosts file and the trusted certificates: only for a machine that is thrown away.
.PARAMETER From
  The release to update from, a tag of this repository.
#>
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 orfixe and the Fling port contributors
param([string]$From = 'v0.13.6', [int]$Minutes = 10)
$ErrorActionPreference = 'Stop'
if (-not $env:GITHUB_ACTIONS) { throw 'update-check.ps1 changes the computer it runs on: GitHub Actions only' }
$Repo = Split-Path -Parent $PSScriptRoot
$T = Join-Path $env:RUNNER_TEMP 'update-check'
New-Item -ItemType Directory -Force "$T\rel", "$T\cert" | Out-Null
function Run([string]$Exe) { & $Exe @args; if ($LASTEXITCODE -ne 0) { throw "$Exe $args failed ($LASTEXITCODE)" } }
function Version([string]$Tree) {
  (Select-String -Path "$Tree\desktop\fling_app.py" -Pattern '^VERSION = "(.+)"').Matches[0].Groups[1].Value
}

# a key of its own, in the place of the release key in both versions
$env:FLING_SIGNING_KEY = "$T\key\throwaway.key"
$env:FLING_SIGN_PASSWORD = 'ci-throwaway'
Push-Location "$Repo\guard"
try { Run cargo build --release --locked -p fling-sign } finally { Pop-Location }
Copy-Item "$Repo\guard\target\release\fling-sign.exe" "$T\fling-sign.exe"
Run "$T\fling-sign.exe" keygen | Out-Null
$Old = "$T\old"
Run git -C $Repo worktree add --detach $Old $From
$was = Version $Old; $new = Version $Repo
if ([version]$new -le [version]$was) { throw "this tree is $new, not newer than ${From}: nothing to update to" }
# the libraries of today for both: the old list has no upper limits
Copy-Item "$Repo\windows\requirements.txt" "$Old\windows\requirements.txt"
foreach ($tree in $Old, $Repo) {
  Copy-Item "$T\key\throwaway.pub" "$tree\security\fling-release.pub"
  Write-Host "::group::build $(Version $tree)"
  $env:FLING_SIGN_PASSWORD = 'ci-throwaway'             # build.ps1 takes it out of its own environment only
  Run powershell -NoProfile -ExecutionPolicy Bypass -File "$tree\windows\build.ps1" -Official
  Write-Host '::endgroup::'
}

# the release: the list as release.ps1 writes it, signed as release.ps1 signs it
$Rel = "$T\rel"; $Ver = $new
Copy-Item "$Repo\dist\Fling-Setup-$new.exe" "$Rel\Flingport-Setup-$new.exe"
$src = (Get-Content "$Repo\windows\release.ps1" -Raw) -replace "`r`n", "`n"
$a = $src.IndexOf('  $Sums = Join-Path $Rel'); $end = '($lines -join "`n") + "`n")'; $b = $src.IndexOf($end)
if ($a -lt 0 -or $b -lt $a) { throw 'the lines that write SHA256SUMS.txt are not found in release.ps1' }
Invoke-Expression $src.Substring($a, $b + $end.Length - $a)
Get-Content "$Rel\SHA256SUMS.txt"
Run "$T\fling-sign.exe" sign "$Rel\SHA256SUMS.txt" --comment "fling-release version=$new"

# GitHub, as FlingPort sees it
$py = "$Repo\build\windows\venv\Scripts\python.exe"
Run $py "$PSScriptRoot\update_check_server.py" cert "$T\cert"
Import-Certificate -FilePath "$T\cert\ca.crt" -CertStoreLocation Cert:\LocalMachine\Root | Out-Null
$hosts = "$env:SystemRoot\System32\drivers\etc\hosts"; $before = [IO.File]::ReadAllText($hosts)
$App = "$env:LOCALAPPDATA\Programs\Fling"; $Conf = "$env:APPDATA\Fling\fling.json"; $Guard = "$env:LOCALAPPDATA\Fling\logs\guard.log"
$server = $null; $ok = $false
function Installed { (Get-Item "$App\Fling.exe" -ErrorAction SilentlyContinue).VersionInfo.ProductVersion }
function Running { @(Get-Process Fling -ErrorAction SilentlyContinue | Where-Object { $_.Path -eq "$App\Fling.exe" }) }
try {
  $server = Start-Process $py -ArgumentList "`"$PSScriptRoot\update_check_server.py`"", 'serve', "`"$T\cert`"", "`"$Rel`"", $new `
    -PassThru -WindowStyle Hidden -RedirectStandardOutput "$T\server.txt" -RedirectStandardError "$T\server-err.txt"
  [IO.File]::WriteAllText($hosts, "$before`r`n127.0.0.1 api.github.com`r`n127.0.0.1 github.com`r`n")
  Start-Sleep 3
  $tag = (Invoke-RestMethod 'https://api.github.com/repos/orfixe/flingport/releases/latest').tag_name
  if ($tag -ne "v$new") { throw "the stand-in for GitHub answers '$tag'" }

  Write-Host "==> $was is installed"
  $p = Start-Process "$Old\dist\Fling-Setup-$was.exe" -PassThru -ArgumentList '/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART', "/LOG=$T\install.txt"
  if (-not $p.WaitForExit(300000) -or $p.ExitCode -ne 0) { throw "the setup of $was failed" }
  if ((Installed) -ne $was) { throw "installed is '$(Installed)', not $was" }
  # as somebody who has used it: the first steps are done
  New-Item -ItemType Directory -Force (Split-Path $Conf) | Out-Null
  # with two TVs added by hand (addresses that exist nowhere: 192.0.2.0/24), their keys, a scene and a panel of its own
  $mine = @'
{"welcome_done": true, "first_run_done": true, "lang": "en",
 "manual": [{"ip": "192.0.2.10", "name": "Living room", "model": "", "manual": true}],
 "samsung": {"tokens": {"192.0.2.11": "12345678"}, "webos_keys": {"192.0.2.12": "0123456789abcdef0123456789abcdef"}},
 "scenes": [{"name": "Movie \u043a\u0438\u043d\u043e", "steps": [{"do": "wake"}, {"do": "volume", "pct": 15}]}],
 "layout": {"preset": null, "order": ["cast", "tv", "modes", "volume", "apps", "keyboard"], "hidden": ["quick"], "tiles": 4, "keys": "l", "pad": null}}
'@
  [IO.File]::WriteAllText($Conf, $mine)
  Start-Process "$App\Fling.exe" -ArgumentList 'tray' -WorkingDirectory $App

  Write-Host "==> waiting for its updater (it looks 1.5 minutes after the start)"
  $until = (Get-Date).AddMinutes($Minutes)
  while ((Get-Date) -lt $until -and -not ((Installed) -eq $new -and (Running).Count -and
         (Select-String -Path $Guard -SimpleMatch "watch: Flingport $new (signed list" -Quiet -ErrorAction SilentlyContinue))) { Start-Sleep 5 }
  if ((Installed) -ne $new) { throw "after $Minutes minutes $(Installed) is installed, not $new" }
  if (-not (Running).Count) { throw "$new is installed, but it was not started again" }
  Start-Sleep 60                                       # the guard compares every file of the new install meanwhile
  if (-not (Running).Count) { throw "$new closed again within a minute" }
  $log = Get-Content $Guard -Raw
  if ($log -notmatch "signed release $([regex]::Escape($new))\): the setup takes over") { throw 'the old guard did not hand over to the setup' }
  if ($log -match 'BLOCKED|TAMPER') { throw 'a guard stopped something' }
  $after = $log.Substring($log.IndexOf("watch: Flingport $new (signed list"))        # the old version's guard writes the same words
  if ($after -notmatch 'check: 0 changed, 0 unlisted, 0 missing') { throw 'the files of the new version were not found whole' }
  # piped: PowerShell doesn't wait for a window program called bare, and its exit code would be lost
  $said = @(& "$App\fling-guard.exe" check $App 2>&1 | ForEach-Object { "$_" }); $code = $LASTEXITCODE
  $said | Write-Host
  if ($code -ne 0 -or -not ($said -match "^signed list: Flingport $([regex]::Escape($new)) ")) { throw "the installed files are not the signed ones (exit $code)" }
  $c = Get-Content $Conf -Raw | ConvertFrom-Json
  if ($c.lang -ne 'en') { throw 'the settings did not survive' }
  $was_ = $mine | ConvertFrom-Json
  foreach ($k in 'scenes', 'layout') {
    $a, $b = $was_.$k, $c.$k | ForEach-Object { ConvertTo-Json @($_) -Depth 9 -Compress }
    if ($a -ne $b) { throw "'$k' did not survive the update: $a became $b" }
  }
  if (@($c.manual | ForEach-Object { $_.ip }) -notcontains '192.0.2.10') { throw 'the TV added by hand did not survive the update' }
  Run $py "$PSScriptRoot\update_check_server.py" keys "$Repo\desktop" "$env:LOCALAPPDATA\Fling\keys" 'samsung=192.0.2.11=12345678' 'lg=192.0.2.12=0123456789abcdef0123456789abcdef'
  if ($c.upd_failed) { throw "FlingPort says the update to $($c.upd_failed) failed" }
  if (Test-Path "$App.previous") { throw 'the old version was left beside the new one' }
  if (-not (Select-String -Path "$T\server.txt" -SimpleMatch 'CUT after' -Quiet)) { throw 'the download was never cut: that was not checked' }
  # one FlingPort by the clock, also after another click on its shortcut (the helpers it starts have words of their own)
  function Panels { @(Get-CimInstance Win32_Process -Filter "Name='Fling.exe'" | Where-Object { $_.CommandLine -match 'Fling\.exe"?\s+(tray|show)?\s*$' }) }
  Start-Process "$App\Fling.exe" -ArgumentList 'show' -WorkingDirectory $App
  Start-Sleep 20
  $open = Panels
  $open | ForEach-Object { Write-Host "    $($_.ProcessId) $($_.CommandLine)" }
  if ($open.Count -ne 1) { throw "$($open.Count) FlingPorts run after the update, not one" }
  $ok = $true
  Write-Host "==> $was updated itself to $new and runs" -ForegroundColor Green
} finally {
  [IO.File]::WriteAllText($hosts, $before)
  foreach ($f in $Guard, "$env:LOCALAPPDATA\Fling\logs\app.log", "$env:LOCALAPPDATA\Fling\logs\setup.log", "$T\server.txt", "$T\server-err.txt") {
    if (Test-Path $f) { Write-Host "::group::$(Split-Path $f -Leaf)"; Get-Content $f -Tail $(if ($ok) { 40 } else { 200 }); Write-Host '::endgroup::' }
  }
  Running | Stop-Process -Force -ErrorAction SilentlyContinue
  if ($server) { Stop-Process -Id $server.Id -Force -ErrorAction SilentlyContinue }
}
