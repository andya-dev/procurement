# Start all local BUYAMIA Like-for-Like Price Check services (Windows Native)
# Usage: .\scripts\start-local.ps1
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot

# Ensure .env exists and load variables into current process so all child backends inherit them
$EnvFile = Join-Path $Root ".env"
if (-not (Test-Path $EnvFile)) {
    Copy-Item (Join-Path $Root ".env.example") $EnvFile
    Write-Host "Created .env from .env.example (add GEMINI_API_KEY anytime for live Cloud LLM)." -ForegroundColor Yellow
}
Get-Content $EnvFile | ForEach-Object {
    if ($_ -match '^\s*([^#][^=]+)=(.*)$') {
        [System.Environment]::SetEnvironmentVariable($matches[1].Trim(), $matches[2].Trim(), "Process")
    }
}

Write-Host "Starting BUYAMIA Like-for-Like Price Check Fleet..." -ForegroundColor Cyan

$Required = @("A")
Start-Process -FilePath "python" -ArgumentList "-m uvicorn app.api.main:app --host 127.0.0.1 --port 8001" -WorkingDirectory "$Root\services\python-fastapi" -WindowStyle Hidden

$RustExe = Join-Path $Root "services\rust-actix\target\release\buyamia-lfl-option-b-rust.exe"
if (Test-Path $RustExe) {
    Start-Process -FilePath $RustExe -WorkingDirectory "$Root\services\rust-actix" -WindowStyle Hidden
    $Required += "B"
}

$GoExe = Join-Path $Root "services\go-fiber\option-c-server.exe"
if (Test-Path $GoExe) {
    Start-Process -FilePath $GoExe -WorkingDirectory "$Root\services\go-fiber" -WindowStyle Hidden
    $Required += "C"
}

Start-Process -FilePath "python" -ArgumentList "-m uvicorn main:app --host 127.0.0.1 --port 8010" -WorkingDirectory "$Root\services\router" -WindowStyle Hidden

# Wait until 100% of started backends report status == "ok" and auto-open http://localhost:8010/check
$ReqCsv = ($Required -join ",")
python (Join-Path $Root "scripts\wait_and_open.py") --url "http://127.0.0.1:8010" --display-url "http://localhost:8010" --require $ReqCsv --open-path "/check" --timeout 90
