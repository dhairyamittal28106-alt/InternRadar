$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $projectRoot
$statePath = Join-Path $projectRoot '.runtime\server.json'
if (-not (Test-Path -LiteralPath $statePath)) { Write-Host 'No InternRadar launcher process is recorded.'; exit 0 }
$state = Get-Content -LiteralPath $statePath | ConvertFrom-Json
$server = Get-Process -Id $state.pid -ErrorAction SilentlyContinue
if ($server) {
    if ($server.Path -ne $state.executable -or $server.StartTime.ToUniversalTime().ToString('o') -ne $state.started) { throw 'Process identity changed. Refusing to stop an unrelated process.' }
    Stop-Process -Id $server.Id
    Write-Host 'InternRadar stopped.'
}
Remove-Item -LiteralPath $statePath

