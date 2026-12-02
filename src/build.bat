@echo off
chcp 65001 >nul
title 体测记录 - 一键打包
cd /d "%~dp0"

echo ============================================================
echo   初中学生体测成绩管理系统 - 一键打包为单个 exe
echo ============================================================
echo.

echo [1/4] 检查 Python 环境...
python --version >nul 2>&1
if errorlevel 1 (
    echo    [错误] 未找到 python 命令。
    echo    请先安装 Python 3.9+ 并勾选 "Add Python to PATH"。
    echo.
    pause
    exit /b 1
)
python --version

echo.
echo [2/4] 安装依赖（openpyxl / matplotlib / pyinstaller）...
python -m pip install --upgrade pip >nul 2>&1
python -m pip install -r requirements.txt
if errorlevel 1 (
    echo    [错误] 依赖安装失败，请检查网络后重试。
    pause
    exit /b 1
)

echo.
echo [3/4] 生成程序图标...
python gen_icon.py
if errorlevel 1 echo    [提示] 图标生成失败，将使用默认图标继续打包。

echo.
echo [4/4] 开始打包（约 1-3 分钟，请耐心等待）...
python -m PyInstaller --noconfirm --clean --onefile --windowed ^
    --name "体测记录" ^
    --icon "assets\icon.ico" ^
    --add-data "assets;assets" ^
    --hidden-import matplotlib.backends.backend_tkagg ^
    --hidden-import sqlcipher3 --hidden-import sqlcipher3.dbapi2 ^
    --collect-binaries sqlcipher3 ^
    --collect-submodules cryptography --collect-binaries cryptography ^
    --exclude-module PySide6 --exclude-module PySide2 ^
    --exclude-module PyQt5 --exclude-module PyQt6 ^
    --exclude-module matplotlib.backends.backend_qtagg ^
    --exclude-module matplotlib.backends.backend_qt5agg ^
    main.py
if errorlevel 1 (
    echo.
    echo    [错误] 打包失败，请把上面的报错信息截图反馈。
    pause
    exit /b 1
)

echo.
echo ============================================================
echo   打包完成！
echo   成品位置：%~dp0dist\体测记录.exe
echo   双击即可运行，无需安装 Python。
echo ============================================================
echo.
if exist "dist\体测记录.exe" (
    echo 是否现在打开 dist 目录？
    choice /c YN /m "按 Y 打开，按 N 退出"
    if errorlevel 2 goto end
    explorer "%~dp0dist"
)
:end
pause
