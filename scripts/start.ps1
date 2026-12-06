$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $projectRoot
$pythonPath = Join-Path $projectRoot '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $pythonPath) -or -not (Test-Path -LiteralPath 'frontend\dist\index.html')) { throw 'Run setup.bat first.' }
try {
    $health = Invoke-RestMethod 'http://127.0.0.1:8000/api/health' -TimeoutSec 2
    if ($health.product -eq 'InternRadar') { Start-Process 'http://127.0.0.1:8000'; exit 0 }
    throw 'Port 8000 is occupied by another app.'
} catch {
    if (Get-NetTCPConnection -LocalPort 8000 -State Listen -ErrorAction SilentlyContinue) { throw 'Port 8000 is occupied. Close the conflicting app first.' }
}
& $pythonPath -m backend.init_db
if ($LASTEXITCODE -ne 0) { throw 'Database migration failed.' }
New-Item -ItemType Directory -Force -Path '.runtime' | Out-Null
$server = Start-Process -FilePath $pythonPath -ArgumentList '-m','uvicorn','backend.main:app','--host','127.0.0.1','--port','8000','--no-access-log' -WorkingDirectory $projectRoot -WindowStyle Hidden -RedirectStandardOutput '.runtime\server.log' -RedirectStandardError '.runtime\server-error.log' -PassThru
@{ pid = $server.Id; started = $server.StartTime.ToUniversalTime().ToString('o'); executable = $pythonPath } | ConvertTo-Json | Set-Content -LiteralPath '.runtime\server.json'
for ($attempt = 0; $attempt -lt 40; $attempt++) {
    Start-Sleep -Milliseconds 500
    try {
        $health = Invoke-RestMethod 'http://127.0.0.1:8000/api/health' -TimeoutSec 1
        if ($health.product -eq 'InternRadar') { Start-Process 'http://127.0.0.1:8000'; Write-Host 'InternRadar is running. Use stop.bat to stop it.'; exit 0 }
    } catch {}
    if ($server.HasExited) { break }
}
throw 'Server failed to start. Check .runtime\server-error.log.'

