# Stop all local BUYAMIA Like-for-Like Price Check services
foreach ($p in @(8001, 8002, 8003, 8010)) {
    Get-NetTCPConnection -LocalPort $p -State Listen -ErrorAction SilentlyContinue | ForEach-Object {
        Stop-Process -Id $_.OwningProcess -Force -ErrorAction SilentlyContinue
        Write-Host "Stopped PID $($_.OwningProcess) on port $p"
    }
}
Write-Host "All local Like-for-Like services stopped." -ForegroundColor Green
