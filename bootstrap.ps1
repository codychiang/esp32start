# ChipForge bootstrap
# 建立工具专用的 Python 环境 (与系统 Python、ESP-IDF 的 Python 环境完全分开)
#   tools\uv\uv.exe        uv 套件管理器
#   tools\python\          uv 下载的 Python 3.12 (可携带)
#   .venv\                 ChipForge 的虚拟环境
param(
    [switch]$Force,          # 删除 .venv 重建
    [switch]$Upgrade         # 重新锁定并升级套件
)
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $Root

$UvDir   = Join-Path $Root 'tools\uv'
$Uv      = Join-Path $UvDir 'uv.exe'
$Venv    = Join-Path $Root '.venv'
$env:UV_PYTHON_INSTALL_DIR = Join-Path $Root 'tools\python'
$env:UV_CACHE_DIR          = Join-Path $Root '.cache\uv'
$env:UV_PYTHON_PREFERENCE  = 'only-managed'

function Step($msg) { Write-Host "==> $msg" -ForegroundColor Cyan }

if (-not (Test-Path $Uv)) {
    Step '下载 uv 套件管理器'
    New-Item -ItemType Directory -Force $UvDir | Out-Null
    $zip = Join-Path $env:TEMP "uv-$([guid]::NewGuid()).zip"
    $urls = @(
        'https://github.com/astral-sh/uv/releases/latest/download/uv-x86_64-pc-windows-msvc.zip'
    )
    $ok = $false
    foreach ($u in $urls) {
        try { Invoke-WebRequest -Uri $u -OutFile $zip -UseBasicParsing; $ok = $true; break }
        catch { Write-Warning "下载失败: $u ($($_.Exception.Message))" }
    }
    if (-not $ok) { throw '无法下载 uv，请检查网络或代理设置。' }
    $tmp = Join-Path $env:TEMP "uv-$([guid]::NewGuid())"
    Expand-Archive -Path $zip -DestinationPath $tmp -Force
    Get-ChildItem $tmp -Recurse -Include 'uv.exe','uvx.exe' | Copy-Item -Destination $UvDir -Force
    Remove-Item $zip, $tmp -Recurse -Force
}

if ($Force -and (Test-Path $Venv)) {
    Step '删除旧的 .venv'
    Remove-Item $Venv -Recurse -Force
}

if (-not (Test-Path (Join-Path $Venv 'Scripts\python.exe'))) {
    Step '建立 Python 3.12 虚拟环境 (.venv)'
    & $Uv venv --python 3.12 $Venv
    if ($LASTEXITCODE) { throw 'uv venv 失败' }
}

if ($Upgrade -or -not (Test-Path 'requirements.lock')) {
    Step '锁定套件版本 (requirements.lock)'
    & $Uv pip compile requirements.in -o requirements.lock --python-version 3.12 --upgrade --quiet
    if ($LASTEXITCODE) { throw 'uv pip compile 失败' }
}

Step '同步套件'
& $Uv pip sync requirements.lock --python (Join-Path $Venv 'Scripts\python.exe')
if ($LASTEXITCODE) { throw 'uv pip sync 失败' }

Step '完成'
