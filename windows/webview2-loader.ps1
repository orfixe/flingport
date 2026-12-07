# Microsoft's WebView2Loader.dll (x64), which desktop/fling_webview2.py opens the widgets' web view with.
# From the official NuGet package, pinned by version and SHA-256. It finds the WebView2 runtime that is
# part of Windows 11 (the runtime itself is not bundled).
#   powershell -ExecutionPolicy Bypass -File windows\webview2-loader.ps1 [-OutFile desktop\WebView2Loader.dll]
param([string]$OutFile = (Join-Path (Split-Path $PSScriptRoot) 'desktop\WebView2Loader.dll'))
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
$Version = '1.0.4370.26'
$PkgSha  = '1c0dacac84b70109b3fd42f90c53a0ba942abc3a87590d7a4e0ccd86e4a06cf4'
$DllSha  = '37996d81f0f3a13e93549f74f722fce25d70b00e93e4a470c34b75d7231bfd1d'

if ((Test-Path $OutFile) -and (Get-FileHash $OutFile -Algorithm SHA256).Hash -eq $DllSha) { return }
$Tmp = Join-Path ([IO.Path]::GetTempPath()) ("fling-webview2-" + [guid]::NewGuid().ToString('n'))
New-Item -ItemType Directory $Tmp | Out-Null
try {
  $Pkg = Join-Path $Tmp 'webview2.zip'
  Invoke-WebRequest "https://api.nuget.org/v3-flatcontainer/microsoft.web.webview2/$Version/microsoft.web.webview2.$Version.nupkg" -OutFile $Pkg -UseBasicParsing
  if ((Get-FileHash $Pkg -Algorithm SHA256).Hash -ne $PkgSha) { throw 'WebView2 package: the SHA-256 does not match.' }
  Add-Type -AssemblyName System.IO.Compression.FileSystem
  $Zip = [IO.Compression.ZipFile]::OpenRead($Pkg)
  try {
    $Dll = Join-Path $Tmp 'WebView2Loader.dll'
    $Entry = $Zip.Entries | Where-Object { $_.FullName -match '^(build/native/x64|runtimes/win-x64/native)/WebView2Loader\.dll$' } | Select-Object -First 1
    if (-not $Entry) { throw 'WebView2 package: no x64 loader inside.' }
    [IO.Compression.ZipFileExtensions]::ExtractToFile($Entry, $Dll)
  } finally { $Zip.Dispose() }
  if ((Get-FileHash $Dll -Algorithm SHA256).Hash -ne $DllSha) { throw 'WebView2Loader.dll: the SHA-256 does not match.' }
  Copy-Item $Dll $OutFile -Force
} finally { Remove-Item $Tmp -Recurse -Force -ErrorAction SilentlyContinue }
