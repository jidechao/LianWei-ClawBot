# OpenCode Bot (Telegram / Feishu) - Windows PowerShell 启动脚本
# 检查 Python、.env，可选检查 OpenCode Server 健康，最后执行 python run.py

$ErrorActionPreference = "Stop"
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8

Write-Host "OpenCode Bot (Telegram / Feishu)"
Write-Host "==============================="
Write-Host ""

# 检查 Python
$py = $null
if (Get-Command python -ErrorAction SilentlyContinue) { $py = "python" }
elseif (Get-Command py -ErrorAction SilentlyContinue) { $py = "py" }
if (-not $py) {
    Write-Host "[ERROR] 未找到 Python，请先安装 Python 3.8+" -ForegroundColor Red
    Read-Host "按 Enter 退出"
    exit 1
}

# 检查 .env
if (-not (Test-Path ".env")) {
    Write-Host "[WARN] 未找到 .env 文件，正在从 .env.example 复制..."
    Copy-Item ".env.example" ".env"
    Write-Host "已创建 .env，请编辑配置后重新运行。"
    Write-Host "需要配置: TELEGRAM_BOT_TOKEN 和/或 FEISHU_APP_ID、FEISHU_APP_SECRET、FEISHU_ENABLED=1"
    Read-Host "按 Enter 退出"
    exit 1
}

# 可选：检查 OpenCode Server
Write-Host ""
Write-Host "检查 OpenCode Server..."
try {
    $null = Invoke-WebRequest -Uri "http://127.0.0.1:4096/global/health" -UseBasicParsing -TimeoutSec 3
} catch {
    Write-Host "[WARN] 无法连接到 OpenCode Server" -ForegroundColor Yellow
    Write-Host "   地址: http://127.0.0.1:4096"
    Write-Host "   请确保已启动: opencode serve --port 4096"
    Write-Host ""
    $cont = Read-Host "是否继续启动 Bot? (y/N)"
    if ($cont -notmatch "^[yY]") { exit 1 }
}

Write-Host ""
Write-Host "启动 Bot..."
Write-Host "按 Ctrl+C 停止"
Write-Host ""

& $py run.py
Read-Host "按 Enter 退出"
