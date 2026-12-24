<#
.SYNOPSIS
  Checks fling.iss: an install, an update, and updates that fail - the installed version must come back,
  and the FlingPort that ran is closed and started again once.
  Builds small setups (define SetupCheck: no shortcuts, no registry) and runs them in a temporary folder.
  The installed FlingPort is not touched. Needs Inno Setup 6.
.EXAMPLE
  powershell -ExecutionPolicy Bypass -File windows\setup-check.ps1
#>
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 orfixe and the Fling port contributors
$ErrorActionPreference = 'Stop'
$Iscc = @("${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe", "$env:ProgramFiles\Inno Setup 6\ISCC.exe",
          "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe") | Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $Iscc) { throw 'Inno Setup 6 not found' }
$T = Join-Path ([IO.Path]::GetTempPath()) ('flingport-setup-' + [guid]::NewGuid().ToString('N').Substring(0, 8))
$App = "$T\app\Fling"
$script:n = 0
function Check($what, $ok) {
  if (-not $ok) { Get-Content "$T\log.txt" -Tail 40 -ErrorAction SilentlyContinue; throw "FAIL: $what" }
  $script:n++; "ok: $what"
}
# In place of FlingPort: "tray" runs until somebody asks it to "quit", as the real one does. It writes down
# each start beside its folder; "second": it was started while one was running.
$Stand = @'
using System; using System.IO; using System.Threading;
static class StandIn {
  static void Main(string[] a) {
    string app = AppDomain.CurrentDomain.BaseDirectory.TrimEnd('\\'), up = Path.GetDirectoryName(app);
    string run = Path.Combine(up, "running"), quit = Path.Combine(up, "quit"), ran = Path.Combine(up, "ran.txt");
    string cmd = a.Length > 0 ? a[0] : "";
    if (cmd == "quit") {
      if (!File.Exists(run)) return;
      File.WriteAllText(quit, "");
      for (int i = 0; i < 100 && File.Exists(run); i++) Thread.Sleep(100);
    } else if (cmd == "tray") {
      try {
        using (new FileStream(run, FileMode.OpenOrCreate, FileAccess.Write, FileShare.Read, 8, FileOptions.DeleteOnClose)) {
          File.Delete(quit);
          File.AppendAllText(ran, File.ReadAllText(Path.Combine(app, "LICENSE")).Trim() + "\n");
          for (int i = 0; i < 1800 && !File.Exists(quit); i++) Thread.Sleep(100);
        }
      } catch (IOException) { File.AppendAllText(ran, "second\n"); }
    }
  }
}
'@
function Build($v) {
  $src = "$T\src-$v"
  New-Item -ItemType Directory -Force "$src\_internal", "$src\extension" | Out-Null
  Copy-Item "$T\stand-in.exe" "$src\Fling.exe"
  foreach ($f in 'fling.manifest', 'LICENSE', '_internal\base_library.zip', "_internal\only-$v.txt", 'extension\a.txt', 'zz-last.txt') {
    Set-Content "$src\$f" $v
  }
  & $Iscc /Qp /DSetupCheck "/DAppVersion=$v" "/DSourceDir=$src" "/DOutDir=$T" "$PSScriptRoot\fling.iss" | Out-Null
  if ($LASTEXITCODE -ne 0) { throw "ISCC failed ($LASTEXITCODE)" }
}
function Run($v, $more = '/relaunch=0') {
  $p = Start-Process "$T\Fling-Setup-$v.exe" -PassThru -ArgumentList '/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART',
    "/DIR=$App", "/LOG=$T\log.txt", $more
  if (-not $p.WaitForExit(120000)) { $p.Kill(); throw 'the setup hangs' }
  $p.ExitCode
}
function Is($v) {
  foreach ($f in 'fling.manifest', 'LICENSE', '_internal\base_library.zip', "_internal\only-$v.txt", 'extension\a.txt') {
    if (-not (Test-Path "$App\$f") -or (Get-Content "$App\$f") -ne $v) { "    not $v`: $f" | Out-Host; return $false }
  }
  (Test-Path "$App\Fling.exe") -and @(Get-ChildItem "$App\_internal").Count -eq 2 -and -not (Test-Path "$App.previous")
}
# every start so far, once the last one is $v and has had time to be followed by another
function Starts($v) {
  $ran = Join-Path (Split-Path $App) 'ran.txt'
  for ($i = 0; $i -lt 60 -and @(Get-Content $ran -ErrorAction SilentlyContinue)[-1] -ne $v; $i++) { Start-Sleep -Milliseconds 500 }
  Start-Sleep 3
  @(Get-Content $ran -ErrorAction SilentlyContinue) -join ' '
}
function Ours { @(Get-Process Fling -ErrorAction SilentlyContinue | Where-Object { $_.Path -like "$T\*" }) }
try {
  New-Item -ItemType Directory -Force "$T\app" | Out-Null
  Add-Type -TypeDefinition $Stand -OutputAssembly "$T\stand-in.exe" -OutputType WindowsApplication
  Build '1.0.0'; Build '1.1.0'
  Check 'a first install' ((Run '1.0.0') -eq 0 -and (Is '1.0.0'))
  Set-Content "$App\mine.txt" 'mine'

  # a folder where the last file has to go: the copying fails after everything else was replaced
  Remove-Item "$App\zz-last.txt"; New-Item -ItemType Directory "$App\zz-last.txt\x" | Out-Null
  $code = Run '1.1.0'
  Check "an update that fails while copying (code $code): the old version is back" ($code -ne 0 -and (Is '1.0.0'))
  Remove-Item "$App\zz-last.txt" -Recurse

  $held = [IO.File]::Open("$App\_internal\base_library.zip", 'Open', 'Read', 'None')
  try { $code = Run '1.1.0' } finally { $held.Close() }
  Check "a file in use (code $code): nothing changed" ($code -ne 0 -and (Is '1.0.0'))
  Check 'the log says which' ([bool](Select-String -Path "$T\log.txt" -Pattern '_internal' -Quiet))

  # what the update before could not delete is still held: the installed version must not be touched
  New-Item -ItemType Directory "$App.previous" | Out-Null
  Set-Content "$App.previous\Fling.exe" 'older'
  $held = [IO.File]::Open("$App.previous\Fling.exe", 'Open', 'Read', 'None')
  try { $code = Run '1.1.0' } finally { $held.Close() }
  Remove-Item "$App.previous" -Recurse -Force
  Check "the version before still in use (code $code): nothing changed" ($code -ne 0 -and (Is '1.0.0'))

  # another setup is at work (a double click on "Install now" in 0.13.6): this one leaves
  $first = [Threading.Mutex]::new($true, 'FlingPortSetup')
  try { $code = Run '1.1.0' } finally { $first.ReleaseMutex(); $first.Dispose() }
  Check "a second setup beside the first (code $code): nothing changed" ($code -ne 0 -and (Is '1.0.0'))

  # switched off in the middle: the old version is still beside the folder
  New-Item -ItemType Directory "$App.previous" | Out-Null
  foreach ($f in '_internal', 'Fling.exe', 'fling.manifest', 'LICENSE', 'extension') { Move-Item "$App\$f" "$App.previous\$f" }
  Check 'an update after a broken one' ((Run '1.1.0') -eq 0 -and (Is '1.1.0'))
  Check 'other files in the folder stay' ((Get-Content "$App\mine.txt") -eq 'mine')

  # as fling_update runs it: over a FlingPort by the clock, which comes back by itself, and only once
  Build '0.13.6'
  foreach ($from in '0.13.6', '1.0.0') {
    $App = "$T\from-$from\Fling"
    Check "$from is installed" ((Run $from) -eq 0 -and (Is $from))
    Start-Process "$App\Fling.exe" tray
    Check "$from runs" ((Starts $from) -eq $from)
    $held = [IO.File]::Open("$App\_internal\base_library.zip", 'Open', 'Read', 'None')
    try { $code = Run '1.1.0' '/relaunch=1' } finally { $held.Close() }
    $s = Starts $from
    Check "an update that can't be done (code $code): $from runs again, once ($s)" (
      $code -ne 0 -and (Is $from) -and $s -eq "$from $from" -and (Ours).Count -eq 1)
    $code = Run '1.1.0' '/relaunch=1'
    $s = Starts '1.1.0'
    Check "$from -> 1.1.0 (code $code): the new one runs, once ($s)" (
      $code -eq 0 -and (Is '1.1.0') -and $s -eq "$from $from 1.1.0" -and (Ours).Count -eq 1)
    & "$App\Fling.exe" quit | Out-Null
    Check 'it quits' ((Ours).Count -eq 0)
  }
  "fling.iss: $script:n checks"
} finally {
  Ours | Stop-Process -Force -ErrorAction SilentlyContinue
  Remove-Item $T -Recurse -Force -ErrorAction SilentlyContinue
}
