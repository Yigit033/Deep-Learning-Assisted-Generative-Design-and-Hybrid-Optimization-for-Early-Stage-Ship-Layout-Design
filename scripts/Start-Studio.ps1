param(
    [string]$Python = "",
    [string]$Workspace = "",
    [string]$Models = "",
    [string]$OdaExe = "",
    [int]$Port = 8765,
    [switch]$Setup,
    [switch]$Build,
    [switch]$NoBrowser
)
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $Root
function Invoke-Checked([string]$Program, [string[]]$Arguments) {
    & $Program @Arguments
    if ($LASTEXITCODE -ne 0) { throw "$Program failed with exit code $LASTEXITCODE" }
}
$Bundled = Join-Path $Root "runtime\python.exe"
$Runtime = (-not $Python) -and (Test-Path -LiteralPath $Bundled)
if ($Runtime) { $Python = $Bundled }
if (-not $Python) {
    $Python = Join-Path $Root ".venv\Scripts\python.exe"
    if (-not (Test-Path -LiteralPath $Python)) {
        if (-not $Setup) { throw "Python environment missing. Run Start-Studio.ps1 -Setup (Python 3.12 required)." }
        Invoke-Checked "py" @("-3.12","-m","venv",".venv")
    }
}
$Python = (Resolve-Path -LiteralPath $Python).Path
if ($Setup -and $Runtime) {
    Write-Host "This package includes its own Python runtime with all dependencies; no setup is needed."
} elseif ($Setup) {
    Invoke-Checked $Python @("-m","pip","install","-r","requirements-optimization.txt","-r","requirements-real-data.txt","-c","constraints.txt")
    if ($Models) {
        Invoke-Checked $Python @("-m","pip","install","torch==2.6.0","--index-url","https://download.pytorch.org/whl/cpu")
        Invoke-Checked $Python @("-m","pip","install","-r","requirements-gnn.txt","-c","constraints.txt")
    }
}
if ($Models -and $Runtime) {
    & $Python -c "import torch, torch_geometric" 2>$null
    if ($LASTEXITCODE -ne 0) { throw "This is the classical edition. AI guidance needs the AI edition of Ship Layout Studio." }
}
if ($Build -or -not (Test-Path "frontend/dist/index.html")) {
    Push-Location frontend
    try {
        if (Test-Path "package-lock.json") { Invoke-Checked "npm.cmd" @("ci") } else { Invoke-Checked "npm.cmd" @("install") }
        Invoke-Checked "npm.cmd" @("run","build")
    } finally { Pop-Location }
}
$Version = (& $Python -c "import ship_layout; print(ship_layout.__version__)").Trim()
if (-not $Workspace) { $Workspace = Join-Path $Root "results/studio" }
$Url = "http://127.0.0.1:$Port/studio/"
$ArgsForServer = @("-m","ship_layout.studio_service","--port","$Port","--workspace",$Workspace)
if ($Models) { $ArgsForServer += @("--network-models",$Models) }
if ($OdaExe) { $ArgsForServer += @("--oda-exe",(Resolve-Path -LiteralPath $OdaExe).Path) }
if (-not $NoBrowser) {
    # Wait for actual service health, not a blind browser launch.
    $null = Start-Job -ScriptBlock {
        param($Url,$Port,$ExpectedVersion)
        for ($i=0;$i -lt 90;$i++) {
            try {
                $h = Invoke-RestMethod -Uri "http://127.0.0.1:$Port/api/v1/health" -TimeoutSec 2
                if ($h.frontend_built -and $h.version -eq $ExpectedVersion) { Start-Process $Url; break }
            } catch {}
            Start-Sleep -Seconds 1
        }
    } -ArgumentList $Url,$Port,$Version
}
Write-Host "Studio: $Url (Ctrl+C stops the local engine)"
Invoke-Checked $Python $ArgsForServer
