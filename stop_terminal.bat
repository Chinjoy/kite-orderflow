@echo off
title Stop Kite Orderflow Terminal
echo Stopping Kite Orderflow Terminal processes...

powershell -Command "Get-CimInstance Win32_Process -Filter \"Name = 'python.exe'\" | Where-Object { $_.CommandLine -like '*data_fetcher.py*' -or $_.CommandLine -like '*backend_server.py*' } | ForEach-Object { Write-Host 'Stopping PID' $_.ProcessId; Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }"

echo Done. All orderflow terminal processes stopped.
pause

