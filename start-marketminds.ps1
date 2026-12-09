# Run from PowerShell: ./start-marketminds.ps1
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
. ./scripts/load-env.ps1
$taskPython = Join-Path $PSScriptRoot 'backend\.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $taskPython)) {
    throw 'First run: python -m venv backend/.venv; backend/.venv/Scripts/python -m pip install -r requirements.txt; npm ci'
}
& $taskPython backend/manage.py migrate --noinput
if ($LASTEXITCODE -ne 0) { throw 'Database setup failed.' }
New-Item -ItemType Directory -Force logs | Out-Null
$apiProcess = $null
$workerProcess = $null
try {
    $apiProcess = Start-Process -FilePath $taskPython -ArgumentList @('backend/manage.py', 'runserver', '127.0.0.1:8000', '--noreload') -WorkingDirectory $PSScriptRoot -WindowStyle Hidden -RedirectStandardOutput logs/api.log -RedirectStandardError logs/api-error.log -PassThru
    $workerProcess = Start-Process -FilePath $taskPython -ArgumentList @('backend/manage.py', 'run_ai_worker') -WorkingDirectory $PSScriptRoot -WindowStyle Hidden -RedirectStandardOutput logs/worker.log -RedirectStandardError logs/worker-error.log -PassThru
    Write-Host 'Ollama must be running. App: http://localhost:5173; Django reports: http://127.0.0.1:8000/reports/'
    Write-Host 'API and worker logs are in logs/. Ctrl-C stops this launcher.'
    & npm.cmd run dev
} finally {
    foreach ($taskProcess in @($apiProcess, $workerProcess)) {
        if ($null -ne $taskProcess -and -not $taskProcess.HasExited) {
            Stop-Process -Id $taskProcess.Id -ErrorAction SilentlyContinue
        }
    }
}
