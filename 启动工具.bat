rem Copyright (c) 2026 softwareSkycmd
rem 协议：PolyForm Noncommercial License 1.0.0，详见 LICENSE。
@echo off
chcp 65001 >nul
title 批量文件整理小工具
cd /d "%~dp0"

if exist "批量文件整理小工具.exe" (
    echo 正在启动（exe 版）...
    start "" "批量文件整理小工具.exe"
    exit /b 0
)

echo 未找到 exe，尝试用 Python 运行源码版...
where python >nul 2>nul
if errorlevel 1 (
    echo [错误] 未找到 Python，且没有 exe。请先安装 Python 3.8+ 或获取 exe 版。
    pause
    exit /b 1
)
python -c "import PyQt6" >nul 2>nul
if errorlevel 1 (
    echo [错误] 缺少 PyQt6，请运行: python -m pip install pyqt6
    pause
    exit /b 1
)
python app_qt.py
