$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
if (-not $env:AMM_DATABASE_URL -and -not $env:PGPASSWORD) {
    $credential = Import-Clixml -LiteralPath (Join-Path $env:LOCALAPPDATA 'AmmLab/amm_app.xml')
    $env:PGPASSWORD = $credential.GetNetworkCredential().Password
}
$listenHost = if ($env:AMM_HOST) { $env:AMM_HOST } else { '127.0.0.1' }
$listenPort = if ($env:AMM_PORT) { [int]$env:AMM_PORT } else { 8765 }
$workerThreads = if ($env:AMM_THREADS) { [int]$env:AMM_THREADS } else { 4 }
if ($listenPort -lt 1 -or $listenPort -gt 65535 -or $workerThreads -lt 1) {
    throw 'Invalid AMM_PORT or AMM_THREADS'
}
& '.\.venv\Scripts\python.exe' -m waitress "--host=$listenHost" "--port=$listenPort" "--threads=$workerThreads" --call src.api:create_app
exit $LASTEXITCODE
