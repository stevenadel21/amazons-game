@echo off
setlocal
cd /d "%~dp0"
title Game of the Amazons

set "PY="
where py >nul 2>nul
if not errorlevel 1 set "PY=py -3"
if not defined PY (
  where python >nul 2>nul
  if not errorlevel 1 set "PY=python"
)
if not defined PY goto nopython

if not exist ".venv\Scripts\python.exe" (
  echo [1/3] Creating a private Python environment in .venv ...
  %PY% -m venv .venv
  if errorlevel 1 goto failed
)
set "PYEXE=.venv\Scripts\python.exe"

"%PYEXE%" -c "import pygame" >nul 2>nul
if errorlevel 1 (
  echo [2/3] Installing pygame ...
  "%PYEXE%" -m pip install --disable-pip-version-check -q pygame
  if errorlevel 1 (
    echo      No internet? Trying the bundled wheels in wheels-win64 ...
    "%PYEXE%" -m pip install --no-index --find-links wheels-win64 pygame
    if errorlevel 1 goto failed
  )
)

echo [3/3] Starting the game ...
"%PYEXE%" amazons_ui_animated.py
if errorlevel 1 goto failed
exit /b 0

:nopython
echo.
echo Python was not found on this computer.
echo Install Python 3.10 or newer (64-bit) from https://www.python.org/downloads/
echo and tick "Add python.exe to PATH" during the install, then run this file again.
echo.
pause
exit /b 1

:failed
echo.
echo Something went wrong - read the message above.
echo If pygame could not be installed, check the internet connection or use Python 3.10-3.13 (64-bit).
echo.
pause
exit /b 1
