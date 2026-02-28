@echo off
setlocal EnableDelayedExpansion
chcp 65001 >nul
echo OpenCode Bot (Telegram / Feishu)
echo ================================

where python >nul 2>nul
if %errorlevel% neq 0 (
    where py >nul 2>nul
    if %errorlevel% neq 0 (
        echo [ERROR] 未找到 Python，请先安装 Python 3.8+
        pause
        exit /b 1
    )
    set PY=py
) else (
    set PY=python
)

if not exist ".env" (
    echo [WARN] 未找到 .env 文件，正在从 .env.example 复制...
    copy .env.example .env
    echo 已创建 .env，请编辑配置后重新运行。
    echo 需要配置: TELEGRAM_BOT_TOKEN 和/或 FEISHU_APP_ID、FEISHU_APP_SECRET、FEISHU_ENABLED=1
    pause
    exit /b 1
)

echo.
echo 检查 OpenCode Server...
powershell -NoProfile -Command "try { $null = Invoke-WebRequest -Uri 'http://127.0.0.1:4096/global/health' -UseBasicParsing -TimeoutSec 3; exit 0 } catch { exit 1 }" 2>nul
if %errorlevel% neq 0 (
    echo [WARN] 无法连接到 OpenCode Server
    echo    地址: http://127.0.0.1:4096
    echo    请确保已启动: opencode serve --port 4096
    echo.
    set /p CONTINUE=是否继续启动 Bot? (y/N): 
    if /i not "!CONTINUE!"=="y" exit /b 1
)

echo.
echo 启动 Bot...
echo 按 Ctrl+C 停止
echo.

%PY% run.py
pause
