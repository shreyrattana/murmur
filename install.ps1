# Installs Murmur in this folder: finds Python, downloads the packages into .venv, and adds shortcuts.
# Nothing here needs administrator rights. Safe to run again, for example after updating or moving the folder.
#   -Yes      don't ask questions        -NoGpu    leave out the NVIDIA libraries
#   -NoStart  don't open Murmur at the end        -NoShortcuts  don't add shortcuts
param([switch]$Yes, [switch]$NoGpu, [switch]$NoStart, [switch]$NoShortcuts)
$ErrorActionPreference = 'Stop'
$here = $PSScriptRoot
Set-Location -LiteralPath $here

function Say($text) { Write-Host ''; Write-Host $text -ForegroundColor Cyan }
function Stop-Here($text) { Write-Host ''; Write-Host $text -ForegroundColor Yellow; exit 1 }
function Ask($question) {
    if ($Yes) { return $true }
    (Read-Host "$question [Y/n]") -notmatch '^\s*n'
}

# Murmur is tested on these. Returns the full path of a 64-bit one, or nothing.
function Find-Python {
    $tries = @(
        @('py', '-3.12'), @('py', '-3.13'), @('python'),
        @("$env:LOCALAPPDATA\Programs\Python\Python312\python.exe"), @("$env:ProgramFiles\Python312\python.exe")
    )
    foreach ($t in $tries) {
        if (-not (Get-Command $t[0] -ErrorAction SilentlyContinue)) { continue }
        $more = @($t | Select-Object -Skip 1)
        $ErrorActionPreference = 'Continue'
        $found = & $t[0] @more -c "import sys, struct; print(sys.executable if sys.version_info[:2] in ((3, 12), (3, 13)) and struct.calcsize('P') == 8 else '')" 2>$null
        $ErrorActionPreference = 'Stop'
        if ($LASTEXITCODE -eq 0 -and $found) { return "$found".Trim() }
    }
}

if (-not (Test-Path 'app\main.py')) {
    Stop-Here "Murmur's files aren't next to this installer. If you opened it inside the zip, extract the whole zip first, then run it from there."
}
if (-not [Environment]::Is64BitOperatingSystem -or $env:PROCESSOR_ARCHITECTURE -eq 'ARM64') {
    Stop-Here 'Murmur needs 64-bit Windows 10 or 11 on an Intel or AMD processor.'
}

Say 'Looking for Python 3.12 or 3.13'
$python = Find-Python
if (-not $python) {
    Write-Host 'It is not on this PC yet. It is free, from python.org.'
    if ((Get-Command winget -ErrorAction SilentlyContinue) -and (Ask 'Install Python 3.12 now?')) {
        winget install --exact --id Python.Python.3.12 --scope user --source winget
        $python = Find-Python
    }
    if (-not $python) {
        Stop-Here 'Install Python 3.12 (64-bit) from https://www.python.org/downloads/windows/ and run this again.'
    }
}
Write-Host "Using $python"

Say 'Getting the packages (about 400 MB the first time)'
$own = Join-Path $here '.venv\Scripts\python.exe'
$works = $false
if (Test-Path $own) {
    $ErrorActionPreference = 'Continue'
    & $own -c 'pass' 2>$null
    $works = $LASTEXITCODE -eq 0
    $ErrorActionPreference = 'Stop'
}
if (-not $works) {
    & $python -m venv --clear .venv
    if ($LASTEXITCODE -ne 0) { Stop-Here 'Python could not make its folder here. Is this folder read-only?' }
}
& $own -m pip install --disable-pip-version-check -r requirements.txt
if ($LASTEXITCODE -ne 0) { Stop-Here 'Some packages did not download. Check your internet connection and run this again.' }

if (-not $NoGpu -and (Get-Command nvidia-smi -ErrorAction SilentlyContinue)) {
    Say 'You have an NVIDIA graphics card'
    if (Ask 'Get the libraries that make speech much faster on it? (1.3 GB)') {
        & $own -m pip install --disable-pip-version-check -r requirements-gpu.txt
        if ($LASTEXITCODE -ne 0) { Write-Host 'That did not work, so Murmur will use the processor. Run this again to retry.' -ForegroundColor Yellow }
    }
}

if (-not $NoShortcuts) {
    Say 'Adding Murmur to the desktop and the Start menu'
    & $own -m app.install
    if ($LASTEXITCODE -ne 0) { Write-Host 'The shortcuts could not be made. You can start Murmur by double-clicking Murmur.pyw.' -ForegroundColor Yellow }
}

Say 'Murmur is installed.'
if (-not $NoStart) {
    Write-Host 'Opening it now. It will take you through the setup.'
    Start-Process (Join-Path $here '.venv\Scripts\pythonw.exe') -ArgumentList "`"$here\Murmur.pyw`"" -WorkingDirectory $here
}
exit 0
