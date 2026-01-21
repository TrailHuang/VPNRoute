@echo off
chcp 936 >nul
echo Building VPN Route Manager...
echo.

echo Checking PyInstaller installation...
pyinstaller --version >nul 2>&1
if %errorlevel% neq 0 (
    echo Installing PyInstaller...
    pip install pyinstaller
    if %errorlevel% neq 0 (
        echo Failed to install PyInstaller!
        pause
        exit /b 1
    )
    echo PyInstaller installed successfully!
    echo.
)

echo Cleaning previous build files...
if exist build rmdir /s /q build
if exist dist rmdir /s /q dist
if exist *.spec del *.spec

echo Starting compilation...
echo.

echo Building executable with PyInstaller...
pyinstaller --onefile --windowed  --name VPNRouteManager vpn_route_manager.py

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