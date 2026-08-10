@echo off
setlocal
cd /d "%~dp0"
title Verus
set "HOST=0.0.0.0"
set "PORT=5001"

where py >nul 2>nul
if %errorlevel%==0 (
  set "PY=py -3"
) else (
  where python >nul 2>nul
  if %errorlevel% neq 0 (
    echo Python was not found.
    echo Install Python 3.10 or newer and enable Add Python to PATH.
    pause
    exit /b 1
  )
  set "PY=python"
)

%PY% --version >nul 2>nul
if %errorlevel% neq 0 (
  echo Python 3 could not be started.
  pause
  exit /b 1
)

echo Checking requirements...
%PY% -c "import flask, requests, bs4, PIL" >nul 2>nul
if %errorlevel% neq 0 (
  echo Installing missing requirements...
  %PY% -m pip install -r requirements.txt
  if %errorlevel% neq 0 (
    echo Failed to install requirements.
    pause
    exit /b 1
  )
)

%PY% -m py_compile app.py
if %errorlevel% neq 0 (
  echo Verus failed its startup check.
  pause
  exit /b 1
)

for /f "delims=" %%i in ('%PY% -c "import socket;s=socket.socket(socket.AF_INET,socket.SOCK_DGRAM);s.connect(('8.8.8.8',80));print(s.getsockname()[0]);s.close()" 2^>nul') do set "LANIP=%%i"
if not defined LANIP set "LANIP=YOUR-PC-IP"

echo.
echo Verus is starting on port 5001.
echo This PC:       http://127.0.0.1:5001
echo Same network:  http://%LANIP%:5001
echo.
echo Open the Same network address on another device connected to the same Wi-Fi or LAN.
echo If Windows Firewall asks, allow Python on Private networks.
echo.
start "" http://127.0.0.1:5001
%PY% app.py
pause
