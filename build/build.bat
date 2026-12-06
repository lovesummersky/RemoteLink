@echo off
chcp 65001 >nul
title RemoteLink - 打包单文件 EXE
cd /d "%~dp0.."

echo ============================================
echo   RemoteLink 单文件 EXE 打包脚本
echo ============================================
echo.

where python >nul 2>nul
if %errorlevel%==0 (
  set PY=python
) else (
  where py >nul 2>nul
  if %errorlevel%==0 (
    set PY=py
  ) else (
    echo [错误] 未找到 Python，请先安装 Python 3.9+ 并勾选 "Add to PATH"
    pause
    exit /b 1
  )
)

echo [1/3] 安装依赖...
%PY% -m pip install --upgrade pip
%PY% -m pip install -r requirements.txt
%PY% -m pip install pyinstaller

echo.
echo [2/3] 打包中（可能需要几分钟）...
%PY% -m PyInstaller build\RemoteLink.spec --noconfirm --clean
if %errorlevel% neq 0 (
  echo [错误] 打包失败
  pause
  exit /b 1
)

echo.
echo [3/3] 完成！
echo.
echo 可执行文件位置： dist\RemoteLink.exe
echo 双击即可运行，无需安装 Python。
echo.
explorer dist
pause
