# Windows. Paste this into PowerShell or Windows Terminal:
#   irm https://raw.githubusercontent.com/walsoup/paste-sloth/main/install.ps1 | iex
$ErrorActionPreference = "Stop"
if (Get-Variable -Name PSNativeCommandUseErrorActionPreference -ErrorAction SilentlyContinue) {
    $PSNativeCommandUseErrorActionPreference = $false
}

$RepoZip = if ($env:PASTE_SLOTH_ZIP) { $env:PASTE_SLOTH_ZIP } else { "https://github.com/walsoup/paste-sloth/archive/refs/heads/main.zip" }

function Write-Title([string]$Text) { Write-Host $Text -ForegroundColor White }
function Write-Dim([string]$Text) { Write-Host $Text -ForegroundColor DarkGray }
function Write-Fail([string]$Text) { Write-Host $Text -ForegroundColor Red; exit 1 }

$Here = $PSScriptRoot
if (-not $Here -and $MyInvocation.MyCommand.Path) {
    $Here = Split-Path -Parent $MyInvocation.MyCommand.Path
}

# `irm ... | iex` has no script path. Download the project, then run that file.
if (-not $Here -or -not (Test-Path (Join-Path $Here "pyproject.toml"))) {
    Write-Title "paste-sloth"
    $Dest = if ($env:PASTE_SLOTH_HOME) { $env:PASTE_SLOTH_HOME } else { Join-Path $env:LOCALAPPDATA "paste-sloth" }
    Write-Host "Downloading into $Dest"
    $tmp = Join-Path $env:TEMP ("paste-sloth-" + [guid]::NewGuid().ToString("N"))
    New-Item -ItemType Directory -Path $tmp | Out-Null
    $zip = Join-Path $tmp "src.zip"
    Invoke-WebRequest -Uri $RepoZip -OutFile $zip
    Expand-Archive -Path $zip -DestinationPath $tmp -Force
    $src = Get-ChildItem -Path $tmp -Directory | Select-Object -First 1
    if (-not $src -or -not (Test-Path (Join-Path $src.FullName "pyproject.toml"))) {
        Remove-Item -Recurse -Force $tmp
        Write-Fail "The download did not contain paste-sloth."
    }
    New-Item -ItemType Directory -Path $Dest -Force | Out-Null
    Copy-Item -Path (Join-Path $src.FullName "*") -Destination $Dest -Recurse -Force
    Remove-Item -Recurse -Force $tmp
    & powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $Dest "install.ps1") @args
    exit $LASTEXITCODE
}

Set-Location $Here
Write-Title "paste-sloth"
Write-Dim "Copy as usual. Ctrl+Space+V pastes the reformatted text."
Write-Host ""

function Test-Python311([string]$Exe, [string[]]$Prefix) {
    & $Exe @Prefix -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 11) else 1)" 2>$null
    return $LASTEXITCODE -eq 0
}

function Find-BasePython {
    $tries = @(
        @{ Exe = "py"; Prefix = @("-3.13") },
        @{ Exe = "py"; Prefix = @("-3.12") },
        @{ Exe = "py"; Prefix = @("-3.11") },
        @{ Exe = "py"; Prefix = @("-3") },
        @{ Exe = "python"; Prefix = @() },
        @{ Exe = "python3"; Prefix = @() }
    )
    foreach ($try in $tries) {
        if (-not (Get-Command $try.Exe -ErrorAction SilentlyContinue)) { continue }
        if (Test-Python311 $try.Exe $try.Prefix) {
            $path = & $try.Exe @($try.Prefix) -c "import sys; print(sys.executable)"
            return $path.Trim()
        }
    }
    return $null
}

$VenvPy = Join-Path $Here ".venv\Scripts\python.exe"
$venvOk = (Test-Path $VenvPy) -and (Test-Python311 $VenvPy @())
if (-not $venvOk) {
    $Base = Find-BasePython
    if (-not $Base) {
        Write-Host "Python 3.11 or newer was not found."
        $answer = Read-Host "Install Python 3.12 with winget now? [Y/n]"
        if ($answer -eq "" -or $answer -match "^[Yy]") {
            if (-not (Get-Command winget -ErrorAction SilentlyContinue)) {
                Write-Fail "winget is not installed. Install Python 3.12 from https://www.python.org/downloads/ and check `"Add python.exe to PATH`", then run this again."
            }
            winget install -e --id Python.Python.3.12 --accept-package-agreements --accept-source-agreements
            $candidates = @(
                (Join-Path $env:LocalAppData "Programs\Python\Python312\python.exe"),
                (Join-Path $env:LocalAppData "Programs\Python\Python313\python.exe")
            )
            $Base = $candidates | Where-Object { Test-Path $_ } | Select-Object -First 1
            if (-not $Base) { $Base = Find-BasePython }
        }
        if (-not $Base) {
            Write-Fail "Install Python 3.12 from https://www.python.org/downloads/ and check `"Add python.exe to PATH`", then run this again."
        }
    }
    Write-Host "Creating a virtual environment with $Base"
    & $Base -m venv (Join-Path $Here ".venv")
    if ($LASTEXITCODE -ne 0) { Write-Fail "Could not create the virtual environment." }
}

Write-Host "Opening the installer."
Write-Host ""
& $VenvPy (Join-Path $Here "install.py") @args
exit $LASTEXITCODE
