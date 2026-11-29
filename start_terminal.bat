@echo off
title Kite Orderflow Terminal Launcher
echo =====================================================================
echo           KITE INSTITUTIONAL ORDERFLOW TERMINAL LAUNCHER
echo =====================================================================
echo.

cd /d "%~dp0"

REM Check for access token
if not exist "access_token.txt" (
    echo [!] access_token.txt not found.
    echo [*] Running update_token.py to authenticate...
    python update_token.py
    if errorlevel 1 (
        echo [-] Authentication failed or cancelled. Exiting.
        pause
        exit /b 1
    )
)

echo [*] Starting Data Fetcher in background window...
start "Kite Orderflow Data Fetcher" cmd /k "title Kite Data Fetcher && python data_fetcher.py"

echo [*] Waiting 3 seconds for WebSocket server to bind...
timeout /t 3 /nobreak >nul

echo [*] Starting Backend Server in background window...
start "Kite Orderflow Backend Server" cmd /k "title Kite Backend Server && python backend_server.py"

echo [*] Waiting 2 seconds for Flask API to warm up...
timeout /t 2 /nobreak >nul

echo [*] Opening TradingView Orderflow Terminal in default browser...
start http://localhost:8050

echo.
echo =====================================================================
echo [SUCCESS] Terminal is running!
echo - Data Fetcher WebSocket: ws://localhost:8765
echo - Web Terminal UI:        http://localhost:8050
echo.
echo To stop all services, run stop_terminal.bat
echo =====================================================================
pause

