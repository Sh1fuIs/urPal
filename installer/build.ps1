# Build the Fast urPal installer.
#   .\installer\build.ps1 -App <folder with "Fast urPal.exe", backend, frontend> -Out <folder>
# Produces <Out>\FastUrPal-Setup.exe. Needs only the .NET Framework C# compiler built into Windows.
param([Parameter(Mandatory)] [string]$App, [Parameter(Mandatory)] [string]$Out, [switch]$Fast)  # -Fast: from before, not needed any more
$ErrorActionPreference = 'Stop'
$here = $PSScriptRoot
$csc = "$env:WINDIR\Microsoft.NET\Framework64\v4.0.30319\csc.exe"
$icon = Join-Path $here '..\backend\urpal.ico'
$work = Join-Path $Out 'installer-build'
New-Item -ItemType Directory -Force $work | Out-Null

# The app's program must have the name the installer starts and links to.
$exe = 'Fast urPal.exe'
if (-not (Test-Path (Join-Path $App $exe))) { throw "$App has no $exe. Build the launcher as $exe." }

# Never ship a key: the app folder's key files must be empty.
foreach ($name in 'api_key.txt', 'api_key_backup.txt') {
    $file = Join-Path $App "backend\$name"
    if ((Test-Path $file) -and (Get-Item $file).Length -gt 0) { throw "$file is not empty. Remove the key first." }
}

# The app's version (its update check goes by it) must match the installer's.
$appVersion = (Get-Content (Join-Path $App 'backend\version.txt') -Raw).Trim()
$setupVersion = [regex]::Match((Get-Content "$here\Installer.cs" -Raw), 'Version = "([^"]+)"').Groups[1].Value
if ($appVersion -ne $setupVersion) { throw "backend\version.txt says $appVersion but Installer.cs says $setupVersion." }

# The license shipped with the app must be the repo's current one.
$license = Join-Path $App 'LICENSE.txt'
if (-not (Test-Path $license) -or
    (Get-Content $license -Raw).Trim() -ne (Get-Content (Join-Path $here '..\LICENSE') -Raw).Trim()) {
    throw "$license is missing or differs from the repo's LICENSE. Copy LICENSE there as LICENSE.txt."
}

# The echo filter for the microphone (backend\echo_out.py) needs it: without it urPal takes a video's words for the user's.
if (-not (Test-Path (Join-Path $App 'backend\lib\numpy'))) { throw "$App has no backend\lib\numpy (pip install numpy --target backend\lib)." }

Add-Type -AssemblyName System.IO.Compression.FileSystem
$payload = Join-Path $work 'payload.zip'
Remove-Item $payload -ErrorAction SilentlyContinue
[IO.Compression.ZipFile]::CreateFromDirectory($App, $payload, 'Optimal', $false)

$common = @('-nologo', '-target:winexe', '-platform:anycpu', '-optimize+',
            "-win32icon:$icon", "-win32manifest:$here\installer.manifest", "-resource:$icon,urpal.ico",
            '-r:System.Windows.Forms.dll', '-r:System.Drawing.dll', '-r:System.IO.Compression.dll',
            '-r:System.IO.Compression.FileSystem.dll', '-r:System.Core.dll')
$sources = "$here\Installer.cs", "$here\FastSetupUi.cs", "$here\KoiWater.cs"
& $csc @common "-out:$work\uninstall.exe" @sources
if ($LASTEXITCODE) { throw 'uninstall.exe failed to build' }
$setup = Join-Path $Out 'FastUrPal-Setup.exe'
& $csc @common "-resource:$payload,payload.zip" "-resource:$work\uninstall.exe,uninstall.exe" "-out:$setup" @sources
if ($LASTEXITCODE) { throw 'Setup failed to build' }
Remove-Item $work -Recurse -Force
Get-Item $setup
