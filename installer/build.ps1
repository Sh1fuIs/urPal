# Build the Jarvis installer.
#   .\installer\build.ps1 -App <folder with E.A.S.Y-J.A.R.V.I.S.exe, backend, frontend> -Out <folder>
# Produces <Out>\E.A.S.Y-J.A.R.V.I.S-Setup.exe. Needs only the .NET Framework C# compiler built into Windows.
param([Parameter(Mandatory)] [string]$App, [Parameter(Mandatory)] [string]$Out)
$ErrorActionPreference = 'Stop'
$here = $PSScriptRoot
$csc = "$env:WINDIR\Microsoft.NET\Framework64\v4.0.30319\csc.exe"
$icon = Join-Path $here '..\backend\jarvis.ico'
$work = Join-Path $Out 'installer-build'
New-Item -ItemType Directory -Force $work | Out-Null

# Never ship a key: the app folder's key files must be empty.
foreach ($name in 'api_key.txt', 'api_key_backup.txt') {
    $file = Join-Path $App "backend\$name"
    if ((Test-Path $file) -and (Get-Item $file).Length -gt 0) { throw "$file is not empty. Remove the key first." }
}

# The app's version (shown in Connections and used for the update popup) must match the installer's.
$appVersion = (Get-Content (Join-Path $App 'backend\version.txt') -Raw).Trim()
$setupVersion = [regex]::Match((Get-Content "$here\Installer.cs" -Raw), 'Version = "([^"]+)"').Groups[1].Value
if ($appVersion -ne $setupVersion) { throw "backend\version.txt says $appVersion but Installer.cs says $setupVersion." }

# The license shipped with the app must be the repo's current one.
$license = Join-Path $App 'LICENSE.txt'
if (-not (Test-Path $license) -or
    (Get-Content $license -Raw).Trim() -ne (Get-Content (Join-Path $here '..\LICENSE') -Raw).Trim()) {
    throw "$license is missing or differs from the repo's LICENSE. Copy LICENSE there as LICENSE.txt."
}

Add-Type -AssemblyName System.IO.Compression.FileSystem
$payload = Join-Path $work 'payload.zip'
Remove-Item $payload -ErrorAction SilentlyContinue
[IO.Compression.ZipFile]::CreateFromDirectory($App, $payload, 'Optimal', $false)

$common = @('-nologo', '-target:winexe', '-platform:anycpu', '-optimize+',
            "-win32icon:$icon", "-win32manifest:$here\installer.manifest", "-resource:$icon,jarvis.ico",
            '-r:System.Windows.Forms.dll', '-r:System.Drawing.dll', '-r:System.IO.Compression.dll',
            '-r:System.IO.Compression.FileSystem.dll', '-r:System.Core.dll')
& $csc @common "-out:$work\uninstall.exe" "$here\Installer.cs" "$here\SetupUi.cs"
if ($LASTEXITCODE) { throw 'uninstall.exe failed to build' }
$setup = Join-Path $Out 'E.A.S.Y-J.A.R.V.I.S-Setup.exe'
& $csc @common "-resource:$payload,payload.zip" "-resource:$work\uninstall.exe,uninstall.exe" "-out:$setup" "$here\Installer.cs" "$here\SetupUi.cs"
if ($LASTEXITCODE) { throw 'Setup failed to build' }
Remove-Item $work -Recurse -Force
Get-Item $setup
