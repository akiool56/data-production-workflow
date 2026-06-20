# EvidenceFlow Studio — 一键启动脚本 (PowerShell)
# 同时启动 FastAPI 后端 + Next.js 前端

$ErrorActionPreference = "Stop"
$ProjectRoot = Split-Path -Parent $PSCommandPath

Write-Host "╔═══════════════════════════════════════════════╗" -ForegroundColor Cyan
Write-Host "║     EvidenceFlow Studio — 一键启动            ║" -ForegroundColor Cyan
Write-Host "╚═══════════════════════════════════════════════╝" -ForegroundColor Cyan
Write-Host ""

# ── 检查依赖 ──────────────────────────────────────────────────────────
try { $nv = node -v; Write-Host "✓ Node.js $nv" -ForegroundColor Green }
catch { Write-Host "❌ Node.js 未安装" -ForegroundColor Red; exit 1 }

try { $pv = python --version 2>&1; $pv = $pv.Trim(); Write-Host "✓ $pv" -ForegroundColor Green }
catch { Write-Host "❌ Python 未安装" -ForegroundColor Red; exit 1 }

# ── 安装依赖 ───────────────────────────────────────────────────────────
$apiDir = "$ProjectRoot\evidenceflow-studio\apps\api"
$webDir = "$ProjectRoot\evidenceflow-studio\apps\web"

Write-Host "`n→ 检查后端依赖..." -ForegroundColor Yellow
Set-Location $apiDir
pip install -r requirements.txt -q 2>$null
Write-Host "  后端依赖就绪" -ForegroundColor Green

if (-not (Test-Path "$webDir\node_modules")) {
    Write-Host "→ 安装前端依赖 (npm install)..." -ForegroundColor Yellow
    Set-Location $webDir
    npm install --silent 2>$null
    Write-Host "  前端依赖就绪" -ForegroundColor Green
} else {
    Write-Host "  前端依赖已存在" -ForegroundColor Green
}

# ── 启动服务（独立窗口） ────────────────────────────────────────────────
Write-Host "`n─────────────────────────────────────────────" -ForegroundColor Cyan
Write-Host " 启动后端 FastAPI (port 8000) ..." -ForegroundColor Cyan
Write-Host "─────────────────────────────────────────────" -ForegroundColor Cyan
$backend = Start-Process -PassThru -WindowStyle Normal -FilePath "python" -ArgumentList "-m uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload" -WorkingDirectory $apiDir
Start-Sleep -Seconds 3

Write-Host "`n─────────────────────────────────────────────" -ForegroundColor Cyan
Write-Host " 启动前端 Next.js (port 3000) ..." -ForegroundColor Cyan
Write-Host "─────────────────────────────────────────────" -ForegroundColor Cyan
$env:NEXT_PUBLIC_API_URL = "http://localhost:8000"
$frontend = Start-Process -PassThru -WindowStyle Normal -FilePath "npx.cmd" -ArgumentList "next dev --port 3000" -WorkingDirectory $webDir
Start-Sleep -Seconds 3

# ── 输出信息 ───────────────────────────────────────────────────────────
Write-Host "`n╔═══════════════════════════════════════════════╗" -ForegroundColor Cyan
Write-Host "║  EvidenceFlow Studio 已启动!                  ║" -ForegroundColor Cyan
Write-Host "║                                               ║" -ForegroundColor Cyan
Write-Host "║  前端:  http://localhost:3000                  ║" -ForegroundColor Green
Write-Host "║  后端:  http://localhost:8000                  ║" -ForegroundColor Green
Write-Host "║  API文档: http://localhost:8000/docs            ║" -ForegroundColor Green
Write-Host "║                                               ║" -ForegroundColor Cyan
Write-Host "║  按 Ctrl+C 停止所有服务                        ║" -ForegroundColor Yellow
Write-Host "╚═══════════════════════════════════════════════╝" -ForegroundColor Cyan

# ── 等待并清理 ────────────────────────────────────────────────────────
Write-Host "`n按 Enter 键停止所有服务..." -ForegroundColor Yellow
Read-Host

Write-Host "`n正在停止服务..." -ForegroundColor Yellow
Stop-Process -Id $backend.Id -Force -ErrorAction SilentlyContinue
Stop-Process -Id $frontend.Id -Force -ErrorAction SilentlyContinue
Start-Sleep -Seconds 1

# 也杀掉可能遗留的进程
Get-Process -Name "python" -ErrorAction SilentlyContinue | Where-Object { $_.CommandLine -match "uvicorn" } | Stop-Process -Force -ErrorAction SilentlyContinue
Get-Process -Name "node" -ErrorAction SilentlyContinue | Where-Object { $_.CommandLine -match "next" } | Stop-Process -Force -ErrorAction SilentlyContinue

Write-Host "所有服务已停止。" -ForegroundColor Yellow
