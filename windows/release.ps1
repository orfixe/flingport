<#
.SYNOPSIS
  Builds and signs a FlingPort release on the maintainer's machine. Asks for the release key
  password once, then:
    1. windows\build.ps1 -Official   (guard built as official, fling.manifest signed)
    2. collects the release files in dist\release: the setup, the Linux .run, the Android APK and
       the macOS files (the browser extension is inside each desktop app, its zips stay in dist\
       for the stores)
    3. writes SHA256SUMS.txt for all of them and signs it (SHA256SUMS.txt.minisig)
    4. checks both signatures with fling-guard
  The Mac files are signed only when something proves where they came from (windows\mac-files.ps1):
  the CI build by GitHub's attestation of exactly its commit; -MacDir (built on the Mac) by
  -MacCommit and -MacCode, which macos/tools/release-code.sh shows on the Mac; -MacFrom <tag> by
  that release's signed list. Otherwise it stops before signing.
  Nothing is uploaded: publishing stays a separate, deliberate step (gh release create).

  -SavePassword keeps the password after a release that signed fine, encrypted with Windows
  DPAPI for this user on this computer only (%LOCALAPPDATA%\Fling-release). Later releases
  then run without asking. Trade-off: any program running as this user can sign a release.
  -ForgetPassword deletes it. -NoPlatformTools builds the setup without Google's adb
  (build.ps1 -NoPlatformTools, docs/packaging-licenses.md).

.EXAMPLE
  powershell -ExecutionPolicy Bypass -File windows\release.ps1
.EXAMPLE
  powershell -ExecutionPolicy Bypass -File windows\release.ps1 -SavePassword
#>
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 orfixe and the Fling port contributors
# Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
param([string]$MacFrom = '', [string]$MacDir = '', [string]$MacCommit = '', [string]$MacCode = '', [switch]$SavePassword, [switch]$ForgetPassword,
      [switch]$NoPlatformTools, [switch]$SkipTests, [switch]$SkipUpdateCheck)
# Windows PowerShell 5.1 started from PowerShell 7 inherits its PSModulePath and then loads PS 7's
# modules (Get-FileHash, Expand-Archive missing or broken): keep 5.1's own (build.ps1 does the same).
if ($PSVersionTable.PSVersion.Major -lt 6) {
  $env:PSModulePath = ($env:PSModulePath -split ';' | Where-Object {
      $_ -and $_ -notmatch 'microsoft\.powershell_|\\Documents\\PowerShell\\|\\Program Files\\PowerShell\\' }) -join ';'
}
$ErrorActionPreference = 'Stop'
$Store = Join-Path $env:LOCALAPPDATA 'Fling-release\sign-password.xml'   # DPAPI: this user, this PC
if ($ForgetPassword) {
  Remove-Item $Store -Force -ErrorAction SilentlyContinue
  Write-Host 'The saved release key password is deleted.' -ForegroundColor Green
  exit 0
}
$Repo = Split-Path -Parent $PSScriptRoot
$Ver  = (Select-String -Path (Join-Path $Repo 'desktop\fling_app.py') -Pattern '^VERSION = "(.+)"').Matches[0].Groups[1].Value
$Bin  = Join-Path $Repo 'guard\target\release'
. (Join-Path $PSScriptRoot 'mac-files.ps1')

# A release is built from a committed tree only: the tag must match the signed files.
$dirty = git -C $Repo status --porcelain --untracked-files=no
if ($dirty) { throw "uncommitted changes - commit them first:`n$($dirty -join "`n")" }
# ... and from a commit whose tests passed on GitHub (0.13.3 and 0.13.4 went out with them red).
# -SkipTests: release anyway (no network, GitHub down).
if (-not $SkipTests) {
  $sha = (git -C $Repo rev-parse HEAD).Trim()
  $gh = Get-Command gh -ErrorAction SilentlyContinue
  $run = @()                                    # one line per run of this commit (main, a dev branch): any that passed counts
  if ($gh) {
    $run = & gh run list -R orfixe/flingport --workflow Tests --commit $sha --limit 5 --json conclusion -q '.[].conclusion' 2>$null
  }
  if (@($run) -notcontains 'success') {
    $why = if (-not $gh) { 'gh (GitHub CLI) is not installed' } elseif (-not (@($run) | Where-Object { $_ })) { 'no finished Tests run for it on GitHub - push the commit and wait' } else { "the Tests run ended with: $(@($run) -join ', ')" }
    throw "tests have not passed for commit $($sha.Substring(0, 7)): $why. -SkipTests releases anyway."
  }
  Write-Host "==> tests passed on GitHub for $($sha.Substring(0, 7))" -ForegroundColor Cyan
}
# ... on which the released version updated itself to this one (windows\update-check.ps1, started by hand): people get
# a release only through the one they have. -SkipUpdateCheck: release anyway; -SkipTests doesn't skip this.
if (-not $SkipUpdateCheck) {
  $sha = (git -C $Repo rev-parse HEAD).Trim()
  $r = Invoke-Said { gh run list -R orfixe/flingport --workflow windows-setup.yml --commit $sha --limit 5 --json conclusion -q '.[].conclusion' }
  if (-not $r.Ok -or @($r.Said -split "`n") -notcontains 'success') {
    throw ("the update from the released version has not passed for commit $($sha.Substring(0, 7)) (GitHub says: '$($r.Said)'). Start it and wait: " +
      'gh workflow run windows-setup.yml -R orfixe/flingport --ref main. -SkipUpdateCheck releases anyway.')
  }
  Write-Host "==> the released version updated itself to $($sha.Substring(0, 7)) on GitHub" -ForegroundColor Cyan
}
$apk = Join-Path $Repo 'android\Fling.apk'
$newest = Get-ChildItem (Join-Path $Repo 'android') -Recurse -File -Include *.java, *.xml |
  Sort-Object LastWriteTime -Descending | Select-Object -First 1
if (-not (Test-Path $apk) -or $newest.LastWriteTime -gt (Get-Item $apk).LastWriteTime) {
  throw "android\Fling.apk is older than $($newest.Name): rebuild it with windows\android-key.ps1 -Build first"
}

# ... signed with the key phones already have, and of this version: a debug-signed or an old APK
# would leave everybody unable to update
$gradle = Get-Content (Join-Path $Repo 'android\build.gradle.kts') -Raw
$want = [regex]::Match($gradle, '\?: "([0-9a-f]{64})"').Groups[1].Value
$tools = Get-ChildItem (Join-Path $env:LOCALAPPDATA 'Android\Sdk\build-tools') -Directory |
  Sort-Object { [version]($_.Name -replace '[^\d.].*$', '') } | Select-Object -Last 1
if (-not $want -or -not $tools) { throw 'cannot check the APK: no fingerprint in build.gradle.kts or no Android build-tools' }
$certs = (& (Join-Path $tools.FullName 'apksigner.bat') verify --print-certs $apk 2>$null) -join "`n"
$got = [regex]::Match($certs, 'certificate SHA-256 digest: ([0-9a-f]{64})').Groups[1].Value
if ($got -ne $want) { throw "android\Fling.apk is not signed with the release key (has '$got'): build it with windows\android-key.ps1 -Build" }
$badge = (& (Join-Path $tools.FullName 'aapt2.exe') dump badging $apk 2>$null) -join "`n"
$apkVer = [regex]::Match($badge, "versionName='([^']+)'").Groups[1].Value
if ($apkVer -ne $Ver) { throw "android\Fling.apk is version '$apkVer', this release is $Ver" }
Write-Host "==> APK: version $apkVer, release certificate" -ForegroundColor Cyan

$saved = Test-Path $Store
if ($saved) {
  $secure = Import-Clixml $Store                  # a SecureString only this Windows user can decrypt
  Write-Host "==> release key password: saved one (-ForgetPassword deletes it)" -ForegroundColor Cyan
} else {
  $secure = Read-Host "FlingPort $Ver - release key password" -AsSecureString
}
$bstr = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secure)
$SignPw = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($bstr)
[Runtime.InteropServices.Marshal]::ZeroFreeBSTR($bstr)
try {
  Write-Host "==> build $Ver (official, signed list)" -ForegroundColor Cyan
  # -NoPlatformTools: the setup without Google's adb (docs/packaging-licenses.md)
  $extra = @(); if ($NoPlatformTools) { $extra += '-NoPlatformTools' }
  # build.ps1 takes the password out of its environment first; nothing else started here gets it
  $env:FLING_SIGN_PASSWORD = $SignPw
  try { & powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $PSScriptRoot 'build.ps1') -Official @extra }
  finally { Remove-Item Env:FLING_SIGN_PASSWORD -ErrorAction SilentlyContinue }
  if ($LASTEXITCODE -ne 0) { throw "build.ps1 failed ($LASTEXITCODE)" }

  Write-Host '==> release files' -ForegroundColor Cyan
  $Rel = Join-Path $Repo 'dist\release'
  Remove-Item $Rel -Recurse -Force -ErrorAction SilentlyContinue
  New-Item -ItemType Directory -Force -Path $Rel | Out-Null
  Copy-Item (Join-Path $Repo "dist\Fling-Setup-$Ver.exe") $Rel
  Copy-Item (Join-Path $Repo 'android\Fling.apk') $Rel
  # The browser extension is not a release file since 0.13.5: the setup, the .run and the Mac app
  # each carry it (extension\chrome for "Load unpacked" and the Firefox build), and no updater,
  # package manager or guard ever asked for the zips. They stay in dist\ for the stores (docs/packages.md).
  # macOS: built by CI (macos-fling.yml, artifact Fling-macOS-private), shipped as Fling.app.zip
  # only (macos/install.sh, taken from main, unpacks it). Take the newest successful CI build
  # of a commit in this release whose macos/ is unchanged up to HEAD — so new Mac features ship;
  # else it stops; -MacFrom <tag> takes an earlier release's zip on purpose.
  $macDone = $false
  if ($MacDir) {
    # built on the Mac itself: its two files, of one build (the installer holds the app zip, and
    # checks it against this release's signed list)
    $app = @('Flingport.app.zip', 'Fling.app.zip') | ForEach-Object { Join-Path $MacDir $_ } |
      Where-Object { Test-Path $_ } | Select-Object -First 1
    $inst = Get-ChildItem $MacDir -Filter "Flingport-$Ver-mac.zip" | Select-Object -First 1
    if (-not $app -or -not $inst) { throw "-MacDir needs Flingport.app.zip and Flingport-$Ver-mac.zip" }
    # copied first, then checked: what is signed is what was looked at
    Copy-Item $app (Join-Path $Rel 'Fling.app.zip') -Force
    Copy-Item $inst.FullName $Rel -Force
    $app = Join-Path $Rel 'Fling.app.zip'; $inst = Join-Path $Rel "Flingport-$Ver-mac.zip"
    Confirm-MacCode $app $inst $Ver $Repo $MacCommit $MacCode
    Confirm-MacPair $app $inst
    Write-Host "    macOS: files from $MacDir, built from $($MacCommit.Substring(0, 7))" -ForegroundColor Cyan
    $macDone = $true
  }
  if (-not $macDone -and -not $MacFrom) {
    # not --status success: GitHub's filtered list can miss a finished run for many minutes
    $runs = (gh run list --repo orfixe/flingport --workflow macos-fling.yml --limit 30 `
      --json databaseId,headSha,conclusion | ConvertFrom-Json) | Where-Object { $_.conclusion -eq 'success' }
    foreach ($r in $runs) {
      # a commit this clone doesn't have: git's complaint, sent to $null, would end the script (PowerShell 5.1)
      if (-not (Invoke-Said { git -C $Repo merge-base --is-ancestor $r.headSha HEAD }).Ok) { continue }    # not in this release
      if (-not (Test-MacCommit $Repo $r.headSha)) { break }         # the Mac app changed since: too old
      $tmp = Join-Path $env:TEMP "fling-mac-$($r.databaseId)"
      Remove-Item $tmp -Recurse -Force -ErrorAction SilentlyContinue
      gh run download $r.databaseId --repo orfixe/flingport -n Fling-macOS-private -D $tmp
      $zip = Join-Path $tmp 'Fling.app.zip'
      if ($LASTEXITCODE -eq 0 -and (Test-Path $zip)) {
        Copy-Item $zip $Rel -Force
        # the Mac installer app (macos/build-installer.sh), from CI builds since 0.11.1
        # the one file a Mac user downloads (macos/build-installer.sh): the app is inside it
        $inst = Join-Path $tmp "Flingport-$Ver-mac.zip"
        if (-not (Test-Path $inst)) { throw "the CI build of $($r.headSha.Substring(0,7)) has no Flingport-$Ver-mac.zip" }
        Copy-Item $inst $Rel -Force
        $app = Join-Path $Rel 'Fling.app.zip'; $inst = Join-Path $Rel "Flingport-$Ver-mac.zip"
        Confirm-MacAttested @($app, $inst) $r.headSha
        Confirm-MacPair $app $inst
        Write-Host "    macOS: CI build of $($r.headSha.Substring(0,7)) (run $($r.databaseId))" -ForegroundColor Cyan
        $macDone = $true
      }
      Remove-Item $tmp -Recurse -Force -ErrorAction SilentlyContinue
      break
    }
  }
  if (-not $macDone) {
    # never an older Mac app by itself: that has to be asked for with -MacFrom <tag>
    if (-not $MacFrom) { throw "no CI build matches this release's Mac app: run macos-fling.yml on HEAD (or pass -MacFrom <tag>)" }
    # GitHub's file storage drops connections in bursts on some networks: try a few times
    $from = Join-Path $Rel 'from'                    # apart from this release's own list
    New-Item -ItemType Directory -Force -Path $from | Out-Null
    for ($try = 1; ; $try++) {
      gh release download $MacFrom --repo orfixe/flingport --dir $from `
        --pattern Flingport.app.zip --pattern Fling.app.zip --pattern SHA256SUMS.txt --pattern SHA256SUMS.txt.minisig --clobber
      if ($LASTEXITCODE -eq 0) {
        # the Mac installer app, when that release has one (not before 0.11.1)
        try { gh release download $MacFrom --repo orfixe/flingport --dir $from `
                --pattern Flingport-Installer-mac.zip --clobber 2>$null } catch { }
        $global:LASTEXITCODE = 0
        break
      }
      if ($try -ge 5) { throw "could not fetch the macOS files of $MacFrom" }
      Write-Host "    download failed, retry $try of 4..." -ForegroundColor Yellow
      Start-Sleep -Seconds (4 * $try)
    }
    $mac = @(Get-ChildItem $from -Filter '*.zip' | ForEach-Object { $_.FullName })
    Confirm-MacSigned $from $MacFrom $mac (Join-Path $Bin 'fling-guard.exe')
    $mac | ForEach-Object { Move-Item $_ $Rel -Force }
    Remove-Item $from -Recurse -Force
  }
  # Linux: Fling-Setup-<v>-linux.run, built by linux/make-run.sh with Git for Windows' bash
  # (igncr: the script itself may have CRLF in a Windows checkout; the payload is made LF)
  $GitDir = Split-Path (Split-Path (Get-Command git).Source)          # ...\Git\cmd\git.exe → ...\Git
  $GitBash = @((Join-Path $GitDir 'bin\bash.exe'), (Join-Path (Split-Path $GitDir) 'bin\bash.exe'),
               (Join-Path $env:ProgramFiles 'Git\bin\bash.exe')) | Where-Object { Test-Path $_ } | Select-Object -First 1
  if (-not $GitBash) { throw "Git Bash not found (Git for Windows; needed for the Linux installer)" }
  Push-Location $Repo
  try { & $GitBash -o igncr linux/make-run.sh dist/release | Out-Host } finally { Pop-Location }
  if ($LASTEXITCODE -ne 0) { throw "linux/make-run.sh failed ($LASTEXITCODE)" }
  # One name for each file: Flingport-... Since 0.13.0 the copies under the old names (Fling-Setup,
  # Fling.apk, Fling.app.zip) are gone: only the updaters of versions up to 0.8.9 looked for those.
  Move-Item (Join-Path $Rel "Fling-Setup-$Ver.exe") (Join-Path $Rel "Flingport-Setup-$Ver.exe")
  Move-Item (Join-Path $Rel 'Fling.apk') (Join-Path $Rel 'Flingport.apk')
  if (Test-Path (Join-Path $Rel 'Fling.app.zip')) {          # a release since 0.13.0 has it under the new name already
    Move-Item (Join-Path $Rel 'Fling.app.zip') (Join-Path $Rel 'Flingport.app.zip') -Force
  }

  Write-Host '==> SHA256SUMS.txt' -ForegroundColor Cyan
  $Sums = Join-Path $Rel 'SHA256SUMS.txt'
  $lines = Get-ChildItem $Rel -File | Where-Object { $_.Name -notlike 'SHA256SUMS*' } | Sort-Object Name |
    ForEach-Object { '{0}  {1}' -f (Get-FileHash $_.FullName -Algorithm SHA256).Hash.ToLower(), $_.Name }
  # The setup once more under the name the updater saves it as. The guard of 0.13.0 to 0.13.6 looks only
  # for that name in the list: without this line it stops the update those versions downloaded.
  $lines = @($lines) + @(@($lines) -match "  Flingport-Setup-$([regex]::Escape($Ver))\.exe$" -replace '  Flingport-Setup-', '  Fling-Setup-')
  [IO.File]::WriteAllText($Sums, ($lines -join "`n") + "`n")
  $env:FLING_SIGN_PASSWORD = $SignPw
  try { & (Join-Path $Bin 'fling-sign.exe') sign $Sums --comment "fling-release version=$Ver" }
  finally { Remove-Item Env:FLING_SIGN_PASSWORD -ErrorAction SilentlyContinue }
  if ($LASTEXITCODE -ne 0) {
    if ($saved) { throw 'signing SHA256SUMS.txt failed - wrong saved password? run with -ForgetPassword, then again' }
    throw 'signing SHA256SUMS.txt failed'
  }
  if ($SavePassword -and -not $saved) {             # only a password that just signed is kept
    New-Item -ItemType Directory -Force -Path (Split-Path $Store) | Out-Null
    $secure | Export-Clixml $Store
    Write-Host "==> password saved for later releases ($Store)" -ForegroundColor Cyan
  }

  Write-Host '==> check' -ForegroundColor Cyan
  # through Invoke-Said: fling-guard is a window program, and PowerShell doesn't wait for one that is called
  # bare: $LASTEXITCODE stays that of the program before it, and these two checks could not fail
  $r = Invoke-Said { & (Join-Path $Bin 'fling-guard.exe') verify $Sums }
  Write-Host $r.Said
  if (-not $r.Ok) { throw 'SHA256SUMS.txt signature does not verify' }
  $r = Invoke-Said { & (Join-Path $Bin 'fling-guard.exe') check (Join-Path $Repo 'build\windows\out\Fling') }
  Write-Host $r.Said
  # "UNSIGNED list" with whole files is exit 0: such a build closes itself as tampered on every computer
  if (-not $r.Ok -or $r.Said -notmatch '(?m)^signed list: ') { throw 'the signed install list does not verify' }
  # winget, Homebrew and F-Droid manifests of this release, for a maintainer to submit
  # (docs/packages.md); outside dist\release, so they are not release files. Never stops a release.
  Write-Host '==> package manifests (dist\packages)' -ForegroundColor Cyan
  try {
    & (Join-Path $Repo 'build\windows\venv\Scripts\python.exe') (Join-Path $Repo 'tools\package_manifests.py') --sums $Sums | Out-Host
    if ($LASTEXITCODE -ne 0) { Write-Host "    not written (exit $LASTEXITCODE)" -ForegroundColor Yellow }
  } catch { Write-Host "    not written: $($_.Exception.Message)" -ForegroundColor Yellow }
  # the top of the release notes: one direct link per system and what the other files are for
  # (GitHub lists the files by name, the ones for people among the ones for the installers)
  try {
    & (Join-Path $Repo 'build\windows\venv\Scripts\python.exe') (Join-Path $Repo 'tools\release_downloads.py') $Rel --out (Join-Path $Repo 'dist\release-notes-downloads.md') | Out-Host
    if ($LASTEXITCODE -ne 0) { Write-Host "    the download table was not written (exit $LASTEXITCODE)" -ForegroundColor Yellow }
  } catch { Write-Host "    the download table was not written: $($_.Exception.Message)" -ForegroundColor Yellow }
  $global:LASTEXITCODE = 0
  Write-Host "==> ready: $Rel" -ForegroundColor Green
  Get-ChildItem $Rel | Format-Table Name, Length
} finally {
  Remove-Item Env:FLING_SIGN_PASSWORD -ErrorAction SilentlyContinue
}
