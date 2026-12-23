# Build the urPal installer.
#   .\installer\build.ps1 -App <folder with urPal.exe, backend, frontend> -Out <folder>
# Produces <Out>\urPal-Setup.exe. Needs only the .NET Framework C# compiler built into Windows.
# -Fast builds the Fast urPal app's installer instead: <Out>\FastUrPal-Setup.exe, for a folder with "Fast urPal.exe".
param([Parameter(Mandatory)] [string]$App, [Parameter(Mandatory)] [string]$Out, [switch]$Fast)
$ErrorActionPreference = 'Stop'
$here = $PSScriptRoot
$csc = "$env:WINDIR\Microsoft.NET\Framework64\v4.0.30319\csc.exe"
$icon = Join-Path $here '..\backend\urpal.ico'
$work = Join-Path $Out 'installer-build'
New-Item -ItemType Directory -Force $work | Out-Null

# The app's program must have the name the installer starts and links to.
$exe = if ($Fast) { 'Fast urPal.exe' } else { 'urPal.exe' }
if (-not (Test-Path (Join-Path $App $exe))) { throw "$App has no $exe. Build the launcher as $exe." }

# Never ship a key: the app folder's key files must be empty.
foreach ($name in 'api_key.txt', 'api_key_backup.txt') {
    $file = Join-Path $App "backend\$name"
    if ((Test-Path $file) -and (Get-Item $file).Length -gt 0) { throw "$file is not empty. Remove the key first." }
}

# The app's version (shown in Connections and used for the update popup) must match the installer's.
$appVersion = (Get-Content (Join-Path $App 'backend\version.txt') -Raw).Trim()
$versions = [regex]::Matches((Get-Content "$here\Installer.cs" -Raw), 'Version = "([^"]+)"')  # FAST's first, classic's last
$setupVersion = $versions[$versions.Count - 1].Groups[1].Value
# Fast urPal has its own version (Installer.cs, FAST); the engine's version.txt stays classic urPal's.
if (-not $Fast -and $appVersion -ne $setupVersion) { throw "backend\version.txt says $appVersion but Installer.cs says $setupVersion." }
# The app reads it from fast-version.txt, which also tells it that it's Fast urPal: its update check looks for fast-v releases.
$fastVersion = Join-Path $App 'backend\fast-version.txt'
if ($Fast) { [IO.File]::WriteAllText($fastVersion, $versions[0].Groups[1].Value) } elseif (Test-Path $fastVersion) { throw "$fastVersion belongs to Fast urPal. Remove it." }

# The license shipped with the app must be the repo's current one.
$license = Join-Path $App 'LICENSE.txt'
if (-not (Test-Path $license) -or
    (Get-Content $license -Raw).Trim() -ne (Get-Content (Join-Path $here '..\LICENSE') -Raw).Trim()) {
    throw "$license is missing or differs from the repo's LICENSE. Copy LICENSE there as LICENSE.txt."
}

# The echo filter for the microphone (backend\echo_out.py) needs it: without it urPal takes a video's words for the user's.
if ($Fast -and -not (Test-Path (Join-Path $App 'backend\lib\numpy'))) { throw "$App has no backend\lib\numpy (pip install numpy --target backend\lib)." }

Add-Type -AssemblyName System.IO.Compression.FileSystem
$payload = Join-Path $work 'payload.zip'
Remove-Item $payload -ErrorAction SilentlyContinue
[IO.Compression.ZipFile]::CreateFromDirectory($App, $payload, 'Optimal', $false)

$common = @('-nologo', '-target:winexe', '-platform:anycpu', '-optimize+',
            "-win32icon:$icon", "-win32manifest:$here\installer.manifest", "-resource:$icon,urpal.ico",
            '-r:System.Windows.Forms.dll', '-r:System.Drawing.dll', '-r:System.IO.Compression.dll',
            '-r:System.IO.Compression.FileSystem.dll', '-r:System.Core.dll')
if ($Fast) { $common += '-define:FAST' }
& $csc @common "-out:$work\uninstall.exe" "$here\Installer.cs" "$here\SetupUi.cs" "$here\FastSetupUi.cs" "$here\KoiWater.cs"
if ($LASTEXITCODE) { throw 'uninstall.exe failed to build' }
$setup = Join-Path $Out $(if ($Fast) { 'FastUrPal-Setup.exe' } else { 'urPal-Setup.exe' })
& $csc @common "-resource:$payload,payload.zip" "-resource:$work\uninstall.exe,uninstall.exe" "-out:$setup" "$here\Installer.cs" "$here\SetupUi.cs" "$here\FastSetupUi.cs" "$here\KoiWater.cs"
if ($LASTEXITCODE) { throw 'Setup failed to build' }
Remove-Item $work -Recurse -Force
Get-Item $setup
