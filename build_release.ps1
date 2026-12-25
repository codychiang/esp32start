# ChipForge 一键发行
#   1. ruff + pytest
#   2. 导出教学 / 说明书网站 (docs\)
#   3. 产生图示
#   4. 绿色版 zip
#   5. Inno Setup 安装程序 (若有安装 Inno Setup 6)
#   6. update.json (含 SHA256)
param(
    [string]$BaseUrl = "",      # 例如 https://example.com/chipforge  (用于 update.json 的下载网址)
    [switch]$SkipTests
)
$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $Root
$Py = Join-Path $Root '.venv\Scripts\python.exe'
if (-not (Test-Path $Py)) { & powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $Root 'bootstrap.ps1') }

function Step($m) { Write-Host "`n==> $m" -ForegroundColor Cyan }

$Version = (& $Py -c "import app; print(app.__version__)").Trim()
Write-Host "ChipForge v$Version" -ForegroundColor Yellow

if (-not $SkipTests) {
    Step '程序码检查 (ruff)'
    & (Join-Path $Root '.venv\Scripts\ruff.exe') check app tests --select E9,F,B --ignore B008
    if ($LASTEXITCODE) { throw 'ruff 检查失败' }
    Step '单元测试 (pytest)'
    & $Py -m pytest -q tests
    if ($LASTEXITCODE) { throw '单元测试失败' }
}

Step '导出教学 / 说明书网站'
& $Py -m app.cli export-docs
if ($LASTEXITCODE) { throw '导出文件失败' }

Step '产生应用程序图示'
& $Py tools\make_icon.py
if ($LASTEXITCODE) { Write-Warning '图示产生失败，沿用现有 chipforge.ico' }

$Dist = Join-Path $Root 'dist'
New-Item -ItemType Directory -Force $Dist | Out-Null

Step '打包 Windows 程序 (PyInstaller)'
& (Join-Path $Root '.venv\Scripts\pyinstaller.exe') (Join-Path $Root 'packaging\chipforge.spec') --noconfirm --distpath (Join-Path $Root 'dist\pyi') --workpath (Join-Path $Root '.cache\pyi-build') --log-level WARN
if ($LASTEXITCODE) { throw 'PyInstaller 打包失败' }

Step '组装成品资料夹 (exe + 资源)'
$Pkg = Join-Path $Dist 'ChipForge'
if (Test-Path $Pkg) { Remove-Item $Pkg -Recurse -Force }
robocopy (Join-Path $Root 'dist\pyi\ChipForge') $Pkg /E /NJH /NJS /NFL /NDL | Out-Null
foreach ($d in 'ui', 'templates', 'parts', 'tutorials', 'manual', 'docs') {
    robocopy (Join-Path $Root $d) (Join-Path $Pkg $d) /E /XD __pycache__ /XF *.pyc /NJH /NJS /NFL /NDL | Out-Null
}
New-Item -ItemType Directory -Force (Join-Path $Pkg 'tools\uv') | Out-Null
Copy-Item tools\voice_server.py (Join-Path $Pkg 'tools')
Copy-Item tools\uv\uv.exe (Join-Path $Pkg 'tools\uv')
Copy-Item CHANGELOG.md, README.md, THIRD_PARTY_LICENSES.txt $Pkg
Write-Host ("  {0}  ({1:N0} MB)" -f $Pkg, ((Get-ChildItem $Pkg -Recurse -File | Measure-Object Length -Sum).Sum / 1MB))

Step '冒烟测试'
$cli = Join-Path $Pkg 'ChipForgeCLI.exe'
$v = (& $cli --run-module esptool version | Select-Object -Last 1)
if (-not $v) { throw 'ChipForgeCLI.exe 无法执行 esptool' }
Write-Host "  ChipForgeCLI.exe OK (esptool $v)"

Step '打包绿色版 zip'
$Zip = Join-Path $Dist "ChipForge-$Version-win64.zip"
if (Test-Path $Zip) { Remove-Item $Zip }
Add-Type -AssemblyName System.IO.Compression.FileSystem
for ($i = 1; $i -le 5; $i++) {   # 新产生的 exe 可能正被防毒软件扫描, 稍等重试
    try { [IO.Compression.ZipFile]::CreateFromDirectory($Pkg, $Zip, 'Optimal', $true); break }
    catch { if (Test-Path $Zip) { Remove-Item $Zip -Force }; if ($i -eq 5) { throw }; Start-Sleep -Seconds (3 * $i) }
}
Write-Host "  $Zip"

Step 'Inno Setup 安装程序'
$Iscc = @("${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe", "$env:ProgramFiles\Inno Setup 6\ISCC.exe", "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe") | Where-Object { Test-Path $_ } | Select-Object -First 1
$Setup = $null
if ($Iscc) {
    $iss = Join-Path $Root 'installer\chipforge.iss'
    $t = [IO.File]::ReadAllText($iss, [Text.Encoding]::UTF8)
    [IO.File]::WriteAllText($iss, $t, (New-Object Text.UTF8Encoding $true))   # Inno 需要 UTF-8 BOM
    & $Iscc /Qp "/DAppVersion=$Version" $iss
    if ($LASTEXITCODE) { throw 'Inno Setup 编译失败' }
    $Setup = Join-Path $Dist "ChipForge-Setup-$Version.exe"
    Write-Host "  $Setup"
} else {
    Write-Warning '找不到 Inno Setup 6 (https://jrsoftware.org/isinfo.php)，略过安装程序，只产生绿色版。'
}

Step '产生 update.json'
$Pick = if ($Setup) { $Setup } else { $Zip }
$Sha = (Get-FileHash $Pick -Algorithm SHA256).Hash.ToLower()
$Name = Split-Path $Pick -Leaf
$Url = if ($BaseUrl) { "$($BaseUrl.TrimEnd('/'))/$Name" } else { $Pick }
$Notes = & $Py -c "import re,pathlib; t=pathlib.Path('CHANGELOG.md').read_text('utf-8'); m=re.search(r'^## .*?\n(.*?)(?=^## |\Z)', t, re.S|re.M); print((m.group(1) if m else '').strip()[:1500])"
$Manifest = [ordered]@{ version = $Version; url = $Url; sha256 = $Sha; notes = ($Notes -join "`n"); published = (Get-Date -Format 'yyyy-MM-dd') }
$Manifest | ConvertTo-Json | Out-File (Join-Path $Dist 'update.json') -Encoding utf8
Write-Host "  $(Join-Path $Dist 'update.json')"

Step "完成 — dist\ 中的档案可以发布了"
Get-ChildItem $Dist | Format-Table Name, @{n='MB';e={[math]::Round($_.Length/1MB,2)}} -AutoSize
