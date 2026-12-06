@echo off
chcp 65001 >nul
title RemoteLink - 一键远程链接
cd /d "%~dp0.."

where python >nul 2>nul
if %errorlevel%==0 (
  python bootstrap.py
) else (
  where py >nul 2>nul
  if %errorlevel%==0 (
    py bootstrap.py
  ) else (
    echo [错误] 未找到 Python，请先安装 Python 3.9+ 并勾选 "Add to PATH"。
    pause
  )
)
pause
