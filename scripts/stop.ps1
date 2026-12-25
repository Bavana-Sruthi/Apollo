# Stops what start.ps1 started. Every universe stays in the archive.
. "$PSScriptRoot\common.ps1"
Write-Host "`nELSEWHERE`n"
Stop-Ours
Set-Location $Root
if (Invoke-Quietly { docker compose stop archive }) { Say 'The archive is closed. Nothing in it was changed.' }
else { Say 'Docker is not running, so the archive was already closed.' }
Write-Host ''
