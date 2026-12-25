@echo off
setlocal EnableExtensions
cd /d "%~dp0"

set "PY_VERSION=3.12.8"
set "PY_URL=https://www.python.org/ftp/python/%PY_VERSION%/python-%PY_VERSION%-amd64.exe"
set "PY_INSTALLER=%TEMP%\python-%PY_VERSION%-amd64.exe"
set "PY_LOCAL=%LOCALAPPDATA%\Programs\Python\Python312\python.exe"
set "PY="

echo ========================================
echo   Build hd2_rpc.exe
echo ========================================
echo.

if not exist hd2rpc\gui.py (
    echo ERROR: folder hd2rpc not found next to this file. Unpack the whole archive.
    pause
    exit /b 1
)

echo [1/3] Looking for Python...
call :find_python
if defined PY goto python_ready

echo Python not found. Downloading and installing Python %PY_VERSION% for the current user...
echo This does not need administrator rights.
powershell -NoProfile -ExecutionPolicy Bypass -Command "[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12; try { Invoke-WebRequest -UseBasicParsing -Uri '%PY_URL%' -OutFile '%PY_INSTALLER%' } catch { exit 1 }"
if errorlevel 1 (
    echo ERROR: Could not download Python.
    echo Check your internet connection or install Python manually from python.org.
    pause
    exit /b 1
)
if not exist "%PY_INSTALLER%" (
    echo ERROR: Python installer file is missing after download.
    pause
    exit /b 1
)

start /wait "" "%PY_INSTALLER%" /quiet InstallAllUsers=0 PrependPath=1 Include_test=0 Include_launcher=0 Include_doc=0
del /F /Q "%PY_INSTALLER%" >nul 2>&1

call :find_python
if not defined PY (
    echo ERROR: Python installation failed.
    echo Install it manually from python.org and tick "Add python.exe to PATH".
    pause
    exit /b 1
)

:python_ready
echo SUCCESS: Using %PY%
echo.

echo [2/3] Installing packages...
%PY% -m pip install --upgrade pyinstaller "pypresence>=4.6.0" psutil pystray pillow numpy windows-capture
if errorlevel 1 (
    echo ERROR: pip failed.
    pause
    exit /b 1
)
rem windnd lets you drop a profile file into the window. Optional: the program works without it.
%PY% -m pip install windnd >nul 2>&1

echo.
echo [3/3] Building exe...
rem Remember where the running copy lives (if any) so it can be reopened after the update.
set "OLDPATH="
for /f "usebackq delims=" %%P in (`powershell -NoProfile -Command "(Get-Process hd2_rpc -ErrorAction SilentlyContinue ^| Select-Object -First 1).Path"`) do set "OLDPATH=%%P"
rem The old copy may still be running (tray) and locks dist\hd2_rpc.exe, so close it first.
taskkill /f /im hd2_rpc.exe >nul 2>&1
timeout /t 2 /nobreak >nul
if exist dist\hd2_rpc.exe del /f /q dist\hd2_rpc.exe >nul 2>&1
if exist dist\hd2_rpc.exe (
    echo ERROR: cannot delete dist\hd2_rpc.exe - it is still in use.
    echo Wait 10 seconds ^(antivirus may be scanning the file^) and run this file again.
    pause
    exit /b 1
)
set "ICON_ARG="
if exist app_icon.ico set "ICON_ARG=--icon app_icon.ico"
set "VER_ARG="
if exist make_version_file.py (
    %PY% make_version_file.py version_info.txt
    if exist version_info.txt set "VER_ARG=--version-file version_info.txt"
)
%PY% -m PyInstaller --onefile --noconsole %ICON_ARG% %VER_ARG% --hidden-import pystray._win32 --paths . --name hd2_rpc hd2_rpc.py
if errorlevel 1 (
    echo ERROR: build failed.
    pause
    exit /b 1
)

rem If the program was running before the update, put the new version in its place and open it again.
if not defined OLDPATH goto :skip_restart
set "NEWPATH=%OLDPATH%"
if /i "%OLDPATH%"=="%CD%\dist\hd2_rpc.exe" goto :do_start
copy /y "dist\hd2_rpc.exe" "%OLDPATH%" >nul 2>&1
if errorlevel 1 (
    echo WARNING: could not replace the old exe, starting the new copy from the dist folder instead.
    set "NEWPATH=%CD%\dist\hd2_rpc.exe"
)
:do_start
echo Starting hd2_rpc again...
start "" "%NEWPATH%" --minimized
:skip_restart

echo.
echo ========================================
echo   DONE: dist\hd2_rpc.exe
echo ========================================
pause
exit /b 0


:find_python
rem The Microsoft Store stub named python.exe fails "--version", so it is skipped.
set "PY="
python --version >nul 2>&1
if not errorlevel 1 (
    set "PY=python"
    exit /b 0
)
py -3 --version >nul 2>&1
if not errorlevel 1 (
    set "PY=py -3"
    exit /b 0
)
if exist "%PY_LOCAL%" (
    "%PY_LOCAL%" --version >nul 2>&1
    if not errorlevel 1 (
        set PY="%PY_LOCAL%"
        exit /b 0
    )
)
exit /b 0
