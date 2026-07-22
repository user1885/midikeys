<#
.SYNOPSIS
    Builds MidiKeys into a Windows executable.

.EXAMPLE
    .\build.ps1              # single file dist\MidiKeys.exe
    .\build.ps1 -OneDir      # dist\MidiKeys\ folder (starts faster)
    .\build.ps1 -Run         # build and run immediately
#>
param(
    [switch]$OneDir,
    [switch]$Console,
    [switch]$Run
)

# Stop is not suitable here: PyInstaller writes progress to stderr, and in Windows
# PowerShell 5.1 that becomes a terminating error. Check the exit code manually.
$ErrorActionPreference = "Continue"
$root = $PSScriptRoot
$python = Join-Path $root ".venv\Scripts\python.exe"
if (-not (Test-Path $python)) { $python = "python" }

Write-Host "== Checking PyInstaller ==" -ForegroundColor Cyan
# Use find_spec instead of "-m PyInstaller --version" so the native command does not write to stderr.
& $python -c "import importlib.util, sys; sys.exit(0 if importlib.util.find_spec('PyInstaller') else 1)"
if ($LASTEXITCODE -ne 0) {
    Write-Host "Installing PyInstaller..." -ForegroundColor Yellow
    & $python -m pip install --disable-pip-version-check pyinstaller
    if ($LASTEXITCODE -ne 0) { throw "Failed to install PyInstaller" }
}

Write-Host "== Preparing icon ==" -ForegroundColor Cyan
& $python (Join-Path $root "tools\make_ico.py")
if ($LASTEXITCODE -ne 0) { throw "Failed to build icon" }

$env:MIDIKEYS_ONEFILE = if ($OneDir) { "0" } else { "1" }
$env:MIDIKEYS_CONSOLE = if ($Console) { "1" } else { "0" }
$name = if ($Console) { "MidiKeys-debug" } else { "MidiKeys" }
Write-Host "== Building exe (mode: $(if ($OneDir) {'folder'} else {'single file'})$(if ($Console) {', with console'})) ==" -ForegroundColor Cyan
& $python -m PyInstaller --noconfirm --clean (Join-Path $root "midikeys.spec")
if ($LASTEXITCODE -ne 0) { throw "Build failed" }

$exe = if ($OneDir) { Join-Path $root "dist\$name\$name.exe" } else { Join-Path $root "dist\$name.exe" }
if (-not (Test-Path $exe)) { throw "Expected file not found: $exe" }
$size = [math]::Round((Get-Item $exe).Length / 1MB, 1)
Write-Host ""
Write-Host "Done: $exe ($size MB)" -ForegroundColor Green
Write-Host "Start minimized to tray: `"$exe`" --minimized" -ForegroundColor Green

if ($Run) { Start-Process -FilePath $exe }