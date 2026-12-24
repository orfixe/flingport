# SPDX-License-Identifier: MIT
# Copyright (c) 2026 orfixe and the Fling port contributors
# Where the Mac files of a release came from. release.ps1 signs them on this PC, and a Mac installs whatever
# that signature covers, so each way in needs a proof that doesn't travel with the files themselves:
#   CI build      GitHub's build attestation: our workflow, our repository, exactly this commit
#   -MacDir       the code macos/tools/release-code.sh showed on the Mac, typed here by the maintainer
#   -MacFrom      that release's own list, signed with the release key
# Functions only, no network of their own but `gh`; tested in desktop/tests/test_release_mac.py.

$MacRepo = 'orfixe/flingport'
$MacWorkflow = 'orfixe/flingport/.github/workflows/macos-fling.yml'
# everything macos/build.sh and macos/build-installer.sh put into the two files, and the workflow itself
$MacInputs = 'macos', 'extension', 'android/assets', 'android/res/raw', 'widgets', 'desktop/mm', 'tools',
  'LICENSE', 'NOTICE', 'CREDITS.md', 'THIRD-PARTY-NOTICES.md', '.github/workflows/macos-fling.yml'

function Get-Sha256([string]$Path) { (Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash.ToLower() }

# A program's words and exit code. Its stderr must not end the script by itself (Windows PowerShell 5.1).
# Not for fling-guard: Invoke-Guard.
function Invoke-Said([scriptblock]$Run) {
  $ErrorActionPreference = 'Continue'
  $global:LASTEXITCODE = $null               # that of the program before is no answer
  $said = (& $Run 2>&1 | ForEach-Object { "$_" }) -join "`n"
  [pscustomobject]@{ Ok = ($LASTEXITCODE -eq 0); Said = $said }
}

# The same for fling-guard.exe, a window program: PowerShell waits for one, and hears it, only when it is piped
# right where it is called. Inside a block that is piped as a whole (Invoke-Said) it says nothing and the code is
# that of the program before: a good release was refused, and a bad signature could pass.
function Invoke-Guard([string]$Guard, [Parameter(ValueFromRemainingArguments)][string[]]$Words) {
  $ErrorActionPreference = 'Continue'
  $global:LASTEXITCODE = $null
  $said = (& $Guard @Words 2>&1 | ForEach-Object { "$_" }) -join "`n"
  [pscustomobject]@{ Ok = ($LASTEXITCODE -eq 0); Said = $said }
}

# The commit is in this release and nothing that goes into the Mac app changed after it.
function Test-MacCommit([string]$Repo, [string]$Sha) {
  if ($Sha -notmatch '^[0-9a-f]{40}$') { return $false }
  if (-not (Invoke-Said { git -C $Repo merge-base --is-ancestor $Sha HEAD }).Ok) { return $false }
  (Invoke-Said { git -C $Repo diff --quiet $Sha HEAD -- $MacInputs }).Ok
}

# The installer people download carries byte for byte the app zip that is signed beside it.
function Confirm-MacPair([string]$App, [string]$Installer) {
  Add-Type -AssemblyName System.IO.Compression.FileSystem
  $zip = [IO.Compression.ZipFile]::OpenRead($Installer)
  try {
    $in = @($zip.Entries | Where-Object { $_.FullName -match '^[^/]+\.app/Contents/Resources/Flingport\.app\.zip$' })
    if ($in.Count -ne 1) { throw "Mac files not signed: there is no app inside $(Split-Path $Installer -Leaf)." }
    $s = $in[0].Open(); $h = [Security.Cryptography.SHA256]::Create()
    try { $got = ([BitConverter]::ToString($h.ComputeHash($s)) -replace '-').ToLower() } finally { $s.Dispose(); $h.Dispose() }
  } finally { $zip.Dispose() }
  if ($got -ne (Get-Sha256 $App)) {
    throw "Mac files not signed: the app inside $(Split-Path $Installer -Leaf) is not $(Split-Path $App -Leaf). They are from two builds."
  }
}

function Confirm-MacAttested([string[]]$Files, [string]$Sha) {
  foreach ($f in $Files) {
    $r = Invoke-Said { gh attestation verify $f --repo $MacRepo --signer-workflow $MacWorkflow --source-digest $Sha --deny-self-hosted-runners }
    if (-not $r.Ok) {
      throw ("Mac files not signed: GitHub does not confirm that $(Split-Path $f -Leaf) was built by macos-fling.yml from commit " +
        "$($Sha.Substring(0, 7)). A run from before the workflow attested its files, or no network: run macos-fling.yml again on HEAD.`n$($r.Said)")
    }
  }
}

# $Dir holds SHA256SUMS.txt and its .minisig of release $Tag, and the files taken from it.
function Confirm-MacSigned([string]$Dir, [string]$Tag, [string[]]$Files, [string]$Guard) {
  $sums = Join-Path $Dir 'SHA256SUMS.txt'
  $r = Invoke-Guard $Guard verify $sums
  if (-not $r.Ok) { throw "Mac files not signed: the list of $Tag is not signed with the release key.`n$($r.Said)" }
  # the version is in the signed comment: the list of another release, put under this tag, doesn't count
  $v = [regex]::Match($r.Said, 'version=(\S+)').Groups[1].Value
  if ($v -ne ($Tag -replace '^v')) { throw "Mac files not signed: the signed list under $Tag is that of version '$v'." }
  $list = @{}
  foreach ($l in [IO.File]::ReadAllLines($sums)) { if ($l -match '^([0-9a-f]{64})  (.+)$') { $list[$Matches[2]] = $Matches[1] } }
  foreach ($f in $Files) {
    $n = Split-Path $f -Leaf
    if ($list[$n] -ne (Get-Sha256 $f)) { throw "Mac files not signed: $n is not the file in the signed list of $Tag." }
  }
}

# The same line as macos/tools/release-code.sh.
function Get-MacCode([string]$App, [string]$Installer, [string]$Version, [string]$Sha) {
  $text = "flingport-mac $Version $Sha $(Get-Sha256 $App) $(Get-Sha256 $Installer)`n"
  $h = [Security.Cryptography.SHA256]::Create()
  try { $x = ([BitConverter]::ToString($h.ComputeHash([Text.Encoding]::ASCII.GetBytes($text))) -replace '-').ToLower() } finally { $h.Dispose() }
  $x.Substring(0, 24)
}

function Confirm-MacCode([string]$App, [string]$Installer, [string]$Version, [string]$Repo, [string]$Commit, [string]$Code) {
  $how = 'On the Mac, right after build.sh and build-installer.sh: bash macos/tools/release-code.sh. Then give what it shows: -MacDir <folder> -MacCommit <commit> -MacCode <code>.'
  if (-not $Commit -or -not $Code) { throw "Mac files not signed: nothing says that the files in -MacDir are the ones your Mac built. $how" }
  if (-not (Test-MacCommit $Repo $Commit.Trim().ToLower())) {
    throw "Mac files not signed: commit '$Commit' is not in this release, or the Mac app's sources changed after it. Build on the Mac from this commit."
  }
  if ((Get-MacCode $App $Installer $Version $Commit.Trim().ToLower()) -ne ($Code -replace '[\s-]').ToLower()) {
    throw "Mac files not signed: the code doesn't fit these files, this version and this commit: they are not what your Mac showed. $how"
  }
}
