@echo off
chcp 65001 >nul
echo ========================================
echo ساخت EXE با pyinstaller
echo ========================================

echo.
echo ساخت EXE...
python -m PyInstaller --version >nul 2>&1
if errorlevel 1 (
  echo PyInstaller نصب نيست. ابتدا اجرا کنيد:
  echo python -m pip install -r requirements-build.txt
  exit /b 1
)

python -m PyInstaller --onefile --windowed --noconfirm --clean ^
  --icon=assets\icon.ico ^
  --name=ElectroCalc ^
  --add-data "assets;assets" ^
  --collect-submodules electrocalc ^
  --collect-data electrocalc ^
  main.py

echo.
echo ========================================
echo تمام! EXE تو پوشه dist
echo (دیتابیس عمداً همراه برنامه کپی نمی‌شود؛
echo  در اولین اجرا کنار EXE ساخته می‌شود.)
echo ========================================
pause
