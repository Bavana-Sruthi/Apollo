# Starts ELSEWHERE. Normally run through "elsewhere-start.cmd".
#   -Rebuild     build the browser again even if nothing changed
#   -NoWindow    do not open it in a web browser
param([switch]$Rebuild, [switch]$NoWindow)
. "$PSScriptRoot\common.ps1"

function Start-Ours($name, $file, $arguments, $folder, $variables = @{}) {
    $before = @{}
    foreach ($key in $variables.Keys) {
        $before[$key] = [Environment]::GetEnvironmentVariable($key)
        [Environment]::SetEnvironmentVariable($key, $variables[$key])
    }
    try {
        $process = Start-Process $file $arguments -WorkingDirectory $folder -WindowStyle Hidden -PassThru `
            -RedirectStandardOutput "$Run\$name.log" -RedirectStandardError "$Run\$name.errors.log"
    } finally {
        foreach ($key in $before.Keys) { [Environment]::SetEnvironmentVariable($key, $before[$key]) }
    }
    $entries = @(Get-Started) + @{ name = $name; id = $process.Id; started = $process.StartTime.ToUniversalTime().ToString('o') }
    ConvertTo-Json @($entries) | Set-Content $State -Encoding UTF8
}

try {
    Write-Host "`nELSEWHERE`n"
    New-Item -ItemType Directory -Force $Run | Out-Null
    if (@(Get-Started | Where-Object { Get-Ours $_ }).Count) { Say 'Already running, so restarting it.' }
    Stop-Ours
    foreach ($port in 3000, 8000) {
        if (Test-Port $port) { throw "Port $port is in use by another program. Close it first (perhaps a development server)." }
    }
    foreach ($tool in 'docker', 'node', 'uv', 'ollama') {
        if (-not (Get-Command $tool -ErrorAction SilentlyContinue)) { throw "$tool is not installed. See README.md." }
    }
    if (-not (Test-Path "$Root\.env")) { Copy-Item "$Root\.env.example" "$Root\.env"; Say 'Created .env.' }

    if (-not (Invoke-Quietly { docker info })) {
        $desktop = "$env:ProgramFiles\Docker\Docker\Docker Desktop.exe"
        if (-not (Test-Path $desktop)) { throw 'Docker is not running. Start it, then try again.' }
        Say 'Starting Docker Desktop. This can take a minute or two.'
        Start-Process $desktop
        Wait-For 'Docker' 180 { Invoke-Quietly { docker info } }
    }
    Set-Location $Root
    if (-not (Invoke-Quietly { docker compose up -d --wait archive })) { throw 'The archive (PostgreSQL) did not start. Try: docker compose logs archive' }
    Say 'The archive is open.'

    # Without a cap, Ollama keeps every prompt it has seen in memory, up to 8 GB of them.
    # It is always one we started ourselves: another might lack the cap, and could not be closed by us.
    $OllamaPort = $OllamaPorts | Where-Object { -not (Test-Port $_) } | Select-Object -First 1
    if (-not $OllamaPort) { throw "Ports $($OllamaPorts[0]) to $($OllamaPorts[-1]) are all in use." }
    foreach ($port in $OllamaPorts | Where-Object { $_ -lt $OllamaPort }) {
        $other = Get-Listener $port
        Say "Port $port belongs to $($other.ProcessName) (process $($other.Id)), which ELSEWHERE did not start. Leaving it alone."
    }
    Start-Ours 'ollama' (Get-Command ollama).Source 'serve' $Root @{
        OLLAMA_HOST = "127.0.0.1:$OllamaPort"; LLAMA_ARG_CACHE_RAM = '0'; OLLAMA_NO_CLOUD = '1'
        OLLAMA_MAX_LOADED_MODELS = '1'; OLLAMA_NUM_PARALLEL = '1'
    }
    Wait-For 'Ollama' 30 { Test-Url "http://127.0.0.1:$OllamaPort/api/version" }
    Say 'The model is within reach.'

    Set-Location "$Root\apps\nexus"
    if (-not (Invoke-Quietly { uv sync --no-dev --inexact })) { throw 'Installing the NEXUS packages failed. Try: cd apps\nexus; uv sync' }
    if (-not (Test-Path "$Root\apps\nexus\.vectors\model.safetensors") -or -not (Test-Path "$Root\apps\nexus\.vectors\tokenizer.json")) {
        Say 'Fetching the word vectors that search uses (30 MB). This happens once.'
        if (-not (Invoke-Quietly { & "$Root\apps\nexus\.venv\Scripts\python.exe" -m services.meaning })) {
            Say 'That did not work. Search will go by words alone until the next start.'
        }
    }
    Start-Ours 'nexus' "$Root\apps\nexus\.venv\Scripts\python.exe" '-m uvicorn api.main:app --host 127.0.0.1 --port 8000' "$Root\apps\nexus" @{
        OLLAMA_BASE_URL = "http://127.0.0.1:$OllamaPort"
    }

    $app = "$Root\apps\browser"
    Set-Location $app
    if (-not (Test-Path node_modules)) {
        Say 'Installing the browser. This happens once.'
        if (-not (Invoke-Quietly { npm ci })) { throw 'Installing the browser packages failed. Try: cd apps\browser; npm ci' }
    }
    $built = Get-Item .next\BUILD_ID -ErrorAction SilentlyContinue
    $newest = Get-ChildItem app, components, lib, stores, package-lock.json, next.config.ts -Recurse -File |
        Sort-Object LastWriteTime | Select-Object -Last 1
    if ($Rebuild -or -not $built -or $newest.LastWriteTime -gt $built.LastWriteTime) {
        Say 'Building the browser. This happens only when it has changed.'
        if (-not (Invoke-Quietly { npx next build })) { throw 'Building the browser failed. Try: cd apps\browser; npm run build' }
    }
    Start-Ours 'browser' (Get-Command node).Source 'node_modules/next/dist/bin/next start -H localhost -p 3000' $app
    Wait-For 'NEXUS' 60 { Test-Url 'http://127.0.0.1:8000/health' }
    Wait-For 'The browser' 60 { Test-Url 'http://localhost:3000' }

    $health = Invoke-RestMethod http://127.0.0.1:8000/health
    if ($health.model.state -eq 'model_missing') { Say "The model is missing. Run once: ollama pull $($health.model.models.weaver)" }
    Write-Host "`n  Ready at http://localhost:3000"
    Write-Host "  To close it: elsewhere-stop.cmd`n"
    if (-not $NoWindow) { Start-Process 'http://localhost:3000' }
} catch {
    Write-Host "`n  $($_.Exception.Message)`n" -ForegroundColor Yellow
    Stop-Ours
    exit 1
}
