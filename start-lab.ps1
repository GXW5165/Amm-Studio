$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
if (-not (Test-Path -LiteralPath '.\.venv\Scripts\python.exe' -PathType Leaf)) {
    throw 'Project Python missing. Create .venv and install requirements.txt (see README).'
}
if (-not (Test-Path -LiteralPath '.\frontend\dist\index.html' -PathType Leaf)) {
    throw 'Frontend build missing. Run npm.cmd --prefix frontend ci and npm.cmd --prefix frontend run build.'
}
if (-not $env:AMM_DATABASE_URL -and -not $env:PGPASSWORD) {
    $credentialPath = Join-Path $env:LOCALAPPDATA 'AmmLab/amm_app.xml'
    if (-not (Test-Path -LiteralPath $credentialPath -PathType Leaf)) {
        throw 'Database credentials missing. Set PGPASSWORD or AMM_DATABASE_URL, or create the Windows credential (see README).'
    }
    $credential = Import-Clixml -LiteralPath $credentialPath
    $env:PGPASSWORD = $credential.GetNetworkCredential().Password
}
$listenHost = if ($env:AMM_HOST) { $env:AMM_HOST } else { '127.0.0.1' }
$listenPort = if ($env:AMM_PORT) { [int]$env:AMM_PORT } else { 8765 }
$workerThreads = if ($env:AMM_THREADS) { [int]$env:AMM_THREADS } else { 4 }
if ($listenPort -lt 1 -or $listenPort -gt 65535 -or $workerThreads -lt 1) {
    throw 'Invalid AMM_PORT or AMM_THREADS'
}
Write-Host ('Starting AMM Studio on {0}:{1}' -f $listenHost, $listenPort)
$proxyArgs = @()
if ($env:AMM_TRUST_PROXY -eq '1') {
    $proxyArgs = @('--trusted-proxy=127.0.0.1', '--trusted-proxy-headers=x-forwarded-for')
}
& '.\.venv\Scripts\python.exe' -m waitress "--host=$listenHost" "--port=$listenPort" "--threads=$workerThreads" @proxyArgs --call src.api:create_app
exit $LASTEXITCODE
