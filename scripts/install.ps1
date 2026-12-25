# Installs what ELSEWHERE needs on Windows. Nothing is downloaded or installed without being asked for first.
#   -Check      only say what is there and what is missing
#   -Yes        answer yes to everything, for somebody who has read this
#   -NoShortcut no entry in the Start menu
# Works in Windows PowerShell 5.1. Changes no system settings and needs no administrator, except that Docker's own installer asks for one.
param([switch]$Check, [switch]$Yes, [switch]$NoShortcut)
$ErrorActionPreference = 'Stop'
$Root = Split-Path $PSScriptRoot -Parent
$Nexus = Join-Path $Root 'apps\nexus'
$Missing = 0

function Say($text) { Write-Host "  $text" }
function Ask($question) {
    if ($Yes) { return $true }
    if (-not [Environment]::UserInteractive -or [Console]::IsInputRedirected) { return $false }
    (Read-Host "  $question [y/N]") -match '^\s*(y|yes)\s*$'
}
# Runs a native program without PowerShell 5.1 treating its progress messages as errors.
function Invoke-Plainly([scriptblock]$command) {
    $ErrorActionPreference = 'Continue'
    & $command 2>&1 | ForEach-Object { if ("$_".Trim()) { Write-Host "    $_" } }
    $LASTEXITCODE -eq 0
}
function Find-Tool($name, $places) {
    $found = Get-Command $name -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($found) { return $found.Source }
    $places | Where-Object { $_ -and (Test-Path $_) } | Select-Object -First 1
}
function Find-Uv { Find-Tool 'uv' @("$env:USERPROFILE\.local\bin\uv.exe", "$env:LOCALAPPDATA\Microsoft\WinGet\Links\uv.exe") }
function Find-Docker { Find-Tool 'docker' @("$env:ProgramFiles\Docker\Docker\resources\bin\docker.exe", "$env:LOCALAPPDATA\Programs\DockerDesktop\resources\bin\docker.exe") }
function Find-Ollama { Find-Tool 'ollama' @("$env:LOCALAPPDATA\Programs\Ollama\ollama.exe") }

function Get-Tool($name, $find, $package, $why, $size, $page) {
    $there = & $find
    if ($there) { Say "$name is there."; return $there }
    Say ''
    Say "$name is missing. $why"
    if ($Check) { $script:Missing++; return $null }
    if (-not (Get-Command winget -ErrorAction SilentlyContinue)) {
        Say "Windows' package manager (winget) is not available, so please get it from $page, then run this again."
        $script:Missing++; return $null
    }
    if (-not (Ask "Download and install $name ($size) with winget? Its own licence applies: $page")) {
        Say "Not installed. You can get it yourself from $page."
        $script:Missing++; return $null
    }
    $null = Invoke-Plainly { winget install --exact --id $package --source winget --accept-source-agreements }
    $there = & $find
    if (-not $there) { Say "$name was not found afterwards. If it asked for a restart, restart Windows and run this again."; $script:Missing++ }
    $there
}

try {
    Write-Host "`nELSEWHERE`n"
    if (-not [Environment]::Is64BitOperatingSystem) { throw 'ELSEWHERE needs a 64-bit Windows.' }
    $memory = [math]::Round((Get-CimInstance Win32_ComputerSystem).TotalPhysicalMemory / 1GB)
    $free = [math]::Round((Get-PSDrive (Split-Path $Root -Qualifier).TrimEnd(':')).Free / 1GB, 1)
    Say "This computer has $memory GB of memory and $free GB free on this drive."
    if ($memory -lt 8) { Say 'That is little. ELSEWHERE is meant for 16 GB, and is slow with less than 8.' }
    if ($free -lt 6) { Say 'A full installation needs about 6 GB: the model 2.5, Docker and the database 2, everything else 1.' }

    $uv = Get-Tool 'uv' ${function:Find-Uv} 'astral-sh.uv' 'It fetches Python and the packages ELSEWHERE is written with, into its own folder.' 'about 20 MB' 'https://docs.astral.sh/uv/'
    $docker = Get-Tool 'Docker Desktop' ${function:Find-Docker} 'Docker.DockerDesktop' 'It runs the database your universes are kept in. It asks for an administrator, and usually for a restart. It is free for personal use.' 'about 600 MB' 'https://docs.docker.com/desktop/'
    $ollama = Get-Tool 'Ollama' ${function:Find-Ollama} 'Ollama.Ollama' 'It runs the language model, on this computer only.' 'about 1 GB' 'https://ollama.com/download'

    $python = Join-Path $Nexus '.venv\Scripts\python.exe'
    if (Test-Path $python) { Say "ELSEWHERE's packages are there." }
    elseif ($Check -or -not $uv) { Say "ELSEWHERE's packages are missing."; $Missing++ }
    elseif (Ask "Download ELSEWHERE's own packages, and Python if it is not there (about 90 MB, into apps\nexus\.venv)?") {
        if (-not (Invoke-Plainly { & $uv sync --project $Nexus --locked --no-dev })) { throw 'That did not work. Is this computer connected to the internet? Run this again to go on.' }
    } else { $Missing++ }

    if (Test-Path $python) {
        $vectors = Join-Path $Nexus '.vectors\model.safetensors'
        if (Test-Path $vectors) { Say 'The word vectors for search are there.' }
        elseif ($Check) { Say 'The word vectors for search are missing. Without them, search goes by words alone.' }
        elseif (Ask 'Download the word vectors that let search go by meaning (30 MB)?') {
            Push-Location $Nexus
            try { if (-not (Invoke-Plainly { & $python -m services.meaning })) { Say 'That did not work. Search goes by words alone until you run this again.' } } finally { Pop-Location }
        }
    }
    if (-not $Check -and -not (Test-Path "$Root\.env")) { Copy-Item "$Root\.env.example" "$Root\.env" }

    if (-not $Check -and $Missing -eq 0) {
        $link = Join-Path ([Environment]::GetFolderPath('Programs')) 'ELSEWHERE.lnk'
        if (-not $NoShortcut -and -not (Test-Path $link) -and (Ask 'Put ELSEWHERE into your Start menu?')) {
            $shortcut = (New-Object -ComObject WScript.Shell).CreateShortcut($link)
            $shortcut.TargetPath = Join-Path $Root 'elsewhere-start.cmd'
            $shortcut.WorkingDirectory = $Root
            $shortcut.WindowStyle = 7
            $icon = Join-Path $Root 'apps\browser\app\favicon.ico'
            if (Test-Path $icon) { $shortcut.IconLocation = $icon }
            $shortcut.Description = 'The internet of worlds that never existed'
            $shortcut.Save()
        }
    }
    Write-Host ''
    if ($Missing) { Say "$(if ($Missing -eq 1) { 'One thing is' } else { "$Missing things are" }) still missing. Run this again when you are ready."; exit 2 }
    Say 'Everything is there. Start it with elsewhere-start.cmd.'
    Say 'The first start fetches the database (150 MB). The language model (2.5 GB) is fetched from inside ELSEWHERE, when you say so.'
} catch {
    Write-Host "`n  $($_.Exception.Message)" -ForegroundColor Yellow
    exit 1
}
