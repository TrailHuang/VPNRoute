@echo off
chcp 65001 >nul
echo Building VPN Route Manager...
echo.

REM Version configuration
set VERSION=1.0.0

REM Generate build time
for /f "tokens=2 delims==" %%a in ('wmic os get localdatetime /value') do set datetime=%%a
set build_time=%datetime:~0,4%-%datetime:~4,2%-%datetime:~6,2% %datetime:~8,2%:%datetime:~10,2%:%datetime:~12,2%

echo Version: %VERSION%
echo Build Time: %build_time%
echo.

echo Checking PyInstaller installation...
python -m pyinstaller --version >nul 2>&1
if %errorlevel% neq 0 (
    echo Installing PyInstaller...
    pip install pyinstaller
    if %errorlevel% neq 0 (
        echo Warning: PyInstaller installation may have failed, but continuing build...
        echo.
    ) else (
        echo PyInstaller installed successfully!
        echo.
    )
) else (
    echo PyInstaller is already installed.
    echo.
)

echo Cleaning previous build files...
if exist build rmdir /s /q build
if exist dist rmdir /s /q dist
if exist *.spec del *.spec

echo Starting compilation...
echo.

echo Building executable with PyInstaller...
python -m PyInstaller --onefile --windowed --name VPNRouteManager vpn_route_manager.py

if %errorlevel% neq 0 (
    echo.
    echo Build failed!
    pause
    exit /b 1
)

echo.
echo ========================================
echo Build completed successfully!
echo ========================================
echo.
echo Executable location: dist\VPNRouteManager.exe
echo.
echo Press any key to open output directory...
pause >nul
explorer dist

pause