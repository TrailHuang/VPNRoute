@echo off
chcp 936 >nul
setlocal enabledelayedexpansion

title VPN Route Manager - Advanced Build Script

echo ========================================
echo    VPN Route Manager - Advanced Build Script
echo ========================================
echo.

echo Checking PyInstaller installation...
pyinstaller --version >nul 2>&1
if %errorlevel% neq 0 (
    echo [INFO] Installing PyInstaller...
    pip install pyinstaller
    if %errorlevel% neq 0 (
        echo [ERROR] Failed to install PyInstaller!
        pause
        exit /b 1
    )
    echo [SUCCESS] PyInstaller installed successfully!
    echo.
)

echo Setting default parameters...
set "EXE_NAME=VPNRouteManager"
set "SCRIPT_FILE=vpn_route_manager.py"
set "ICON_FILE="
set "ADD_CONSOLE=false"
set "CLEAN_BUILD=true"

echo Parsing command line arguments...
:parse_args
if "%~1"=="" goto :end_parse
if /i "%~1"=="--name" (
    set "EXE_NAME=%~2"
    shift
    shift
    goto :parse_args
)
if /i "%~1"=="--console" (
    set "ADD_CONSOLE=true"
    shift
    goto :parse_args
)
if /i "%~1"=="--no-clean" (
    set "CLEAN_BUILD=false"
    shift
    goto :parse_args
)
if /i "%~1"=="--icon" (
    set "ICON_FILE=--icon=%~2"
    shift
    shift
    goto :parse_args
)
shift
goto :parse_args

:end_parse

echo [CONFIG] Build parameters:
echo          - Output filename: %EXE_NAME%.exe
echo          - Source script: %SCRIPT_FILE%
echo          - Console mode: %ADD_CONSOLE%
echo          - Clean build: %CLEAN_BUILD%
if not "%ICON_FILE%"=="" (
    echo          - Icon file: %ICON_FILE%
)
echo.

echo Cleaning previous build files...
if "%CLEAN_BUILD%"=="true" (
    echo [CLEAN] Cleaning previous build files...
    if exist build rmdir /s /q build >nul 2>&1
    if exist dist rmdir /s /q dist >nul 2>&1
    if exist *.spec del *.spec >nul 2>&1
    echo [DONE] Cleaning completed
    echo.
)

echo Building PyInstaller command...
set "PYINSTALLER_CMD=pyinstaller --onefile"

if "%ADD_CONSOLE%"=="false" (
    set "PYINSTALLER_CMD=!PYINSTALLER_CMD! --windowed"
)

if not "%ICON_FILE%"=="" (
    set "PYINSTALLER_CMD=!PYINSTALLER_CMD! %ICON_FILE%"
)

set "PYINSTALLER_CMD=!PYINSTALLER_CMD! --name %EXE_NAME% %SCRIPT_FILE%"

echo [BUILD] Starting compilation...
echo          Command: %PYINSTALLER_CMD%
echo.

echo Executing build...
%PYINSTALLER_CMD%

if %errorlevel% neq 0 (
    echo.
    echo [ERROR] Build failed!
    echo.
    echo Possible solutions:
    echo 1. Check Python environment
    echo 2. Verify all dependencies are installed
    echo 3. Check error logs for details
    echo.
    pause
    exit /b 1
)

echo.
echo ========================================
echo [SUCCESS] Build completed!
echo ========================================
echo.
echo Output file: dist\%EXE_NAME%.exe

echo Checking if file exists...
if exist "dist\%EXE_NAME%.exe" (
    for %%F in ("dist\%EXE_NAME%.exe") do (
        set "file_size=%%~zF"
        set /a "file_size_mb=!file_size!/1024/1024"
        echo File size: !file_size_mb! MB
    )
    echo Creation time: %time%
    echo.
    
    echo [OPTIONS] Please choose an action:
    echo 1. Open output directory
    echo 2. Run program
    echo 3. Exit
    echo.
    
    choice /c 123 /n /m "Please enter option (1-3): "
    
    if !errorlevel! equ 1 (
        explorer dist
    )
    if !errorlevel! equ 2 (
        echo [START] Starting program...
        start "" "dist\%EXE_NAME%.exe"
    )
) else (
    echo [WARNING] Output file not found!
)

echo.
pause