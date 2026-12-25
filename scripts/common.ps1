# Shared by start.ps1 and stop.ps1. Works in Windows PowerShell 5.1.
$ErrorActionPreference = 'Stop'
$Root = Split-Path $PSScriptRoot -Parent
$Run = Join-Path $Root '.run'
$State = Join-Path $Run 'processes.json'
$OllamaPort = 11435   # its own, so that an Ollama you already use is left alone

function Say($text) { Write-Host "  $text" }

function Test-Port($port) {
    [bool](Get-NetTCPConnection -State Listen -LocalPort $port -ErrorAction SilentlyContinue)
}

function Wait-For($what, $seconds, [scriptblock]$ready) {
    $end = (Get-Date).AddSeconds($seconds)
    while (-not (& $ready)) {
        if ((Get-Date) -gt $end) { throw "$what did not start within $seconds seconds. See the logs in $Run." }
        Start-Sleep -Milliseconds 500
    }
}

function Test-Url($url) {
    try { (Invoke-WebRequest $url -UseBasicParsing -TimeoutSec 5).StatusCode -eq 200 } catch { $false }
}

# Runs a native program without PowerShell 5.1 treating its progress messages as errors.
function Invoke-Quietly([scriptblock]$command) {
    $ErrorActionPreference = 'Continue'
    & $command 2>&1 | Out-Null
    $LASTEXITCODE -eq 0
}

function Get-Started {
    if (Test-Path $State) { @((Get-Content $State -Raw | ConvertFrom-Json) | ForEach-Object { $_ }) } else { @() }
}

# The process we started, or nothing if it ended and its number was given to something else.
function Get-Ours($entry) {
    $process = Get-Process -Id $entry.id -ErrorAction SilentlyContinue
    if ($process -and $process.StartTime.ToUniversalTime().ToString('o') -eq $entry.started) { $process }
}

function Stop-Tree($id) {
    foreach ($child in Get-CimInstance Win32_Process -Filter "ParentProcessId=$id") { Stop-Tree $child.ProcessId }
    Stop-Process -Id $id -Force -ErrorAction SilentlyContinue
}

function Stop-Ours {
    foreach ($entry in Get-Started) {
        if (Get-Ours $entry) { Stop-Tree $entry.id; Say "Stopped $($entry.name)." }
    }
    if (Test-Path $State) { Remove-Item $State }
}
