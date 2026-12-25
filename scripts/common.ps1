# Shared by start.ps1 and stop.ps1. Works in Windows PowerShell 5.1.
$ErrorActionPreference = 'Stop'
$Root = Split-Path $PSScriptRoot -Parent
$Run = Join-Path $Root '.run'
$State = Join-Path $Run 'processes.json'
$OllamaPorts = 11435..11444   # never 11434, where an Ollama you already use is left alone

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

# Who is listening on a port, or nothing.
function Get-Listener($port) {
    $id = (Get-NetTCPConnection -State Listen -LocalPort $port -ErrorAction SilentlyContinue | Select-Object -First 1).OwningProcess
    if ($id) { Get-Process -Id $id -ErrorAction SilentlyContinue }
}

function Stop-Tree($id) {
    $process = Get-CimInstance Win32_Process -Filter "ProcessId=$id"
    if (-not $process) { return }
    foreach ($child in Get-CimInstance Win32_Process -Filter "ParentProcessId=$id") {
        # Windows gives numbers out again. Whatever is older than its "parent" is somebody else's.
        if ($child.CreationDate -ge $process.CreationDate) { Stop-Tree $child.ProcessId }
    }
    Stop-Process -Id $id -Force -ErrorAction SilentlyContinue
}

# Stops only what we have a record of having started, and forgets only what has really stopped.
function Stop-Ours {
    $left = @()
    foreach ($entry in Get-Started) {
        $process = Get-Ours $entry
        if (-not $process) { continue }
        Stop-Tree $entry.id
        if ($process.WaitForExit(10000)) { Say "Stopped $($entry.name)." }
        else { $left += $entry; Say "$($entry.name) (process $($entry.id)) did not stop. Running this again will try again." }
    }
    if ($left.Count) { ConvertTo-Json @($left) | Set-Content $State -Encoding UTF8 }
    elseif (Test-Path $State) { Remove-Item $State }
}
