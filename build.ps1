# 重新打包成单文件 exe
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot

# 选一个装了 pygame + PyInstaller 的解释器：环境变量 TD_PY 优先，其次按常见位置探测
$py = $env:TD_PY
if (-not $py -or -not (Test-Path $py)) {
    $cands = @(
        "$env:LOCALAPPDATA\Programs\Python\Python313\python.exe",
        'D:\Program Files\Python314\python.exe',
        'python'
    )
    # 豆包运行环境自带的解释器（可能只有一个装了 pygame）
    $cands += (Get-ChildItem "$env:LOCALAPPDATA\Doubao\User Data\sandbox_runtime\bases\*\python\python.exe" -ErrorAction SilentlyContinue).FullName
    $py = $null
    foreach ($c in $cands) {
        try {
            & $c -c "import pygame, PyInstaller" 2>$null
            if ($LASTEXITCODE -eq 0) { $py = $c; break }
        } catch { }
    }
}
if (-not $py) { throw '找不到同时装了 pygame 和 PyInstaller 的 python，请设置环境变量 TD_PY' }
Write-Host "使用解释器: $py"

if (-not (Test-Path 'icon.ico')) { & $py make_icon.py }

# ---- 打包前自检：语法 + 越界回归 + 数值平衡 + 性能，任何一项失败就停下 ----
$preTmp = Join-Path $env:TEMP ('td_build_' + [guid]::NewGuid().ToString('N').Substring(0, 8))
New-Item -ItemType Directory -Path $preTmp | Out-Null
$oldAppData = $env:APPDATA
$oldVideo = $env:SDL_VIDEODRIVER
$oldAudio = $env:SDL_AUDIODRIVER
$env:APPDATA = $preTmp              # 自检只写临时存档，绝不动真实 save.json
$env:SDL_VIDEODRIVER = 'dummy'
$env:SDL_AUDIODRIVER = 'dummy'
try {
    & $py -m py_compile td_game.py
    if ($LASTEXITCODE -ne 0) { throw 'py_compile 失败' }
    Write-Host '[1/4] 语法检查 OK'
    & $py check_bounds.py | Select-Object -Last 3
    if ($LASTEXITCODE -ne 0) { throw 'check_bounds.py 失败（塔会朝界外/未出现的怪开火）' }
    Write-Host '[2/4] 越界回归 OK'
    & $py balance_check.py | Select-Object -Last 2
    if ($LASTEXITCODE -ne 0) { throw 'balance_check.py 失败（数值跑不通）' }
    Write-Host '[3/4] 数值平衡 OK'
    & $py perf_check.py | Select-Object -Last 5
    if ($LASTEXITCODE -ne 0) { throw 'perf_check.py 失败（塔多时每帧耗时超预算）' }
    Write-Host '[4/4] 性能体检 OK'
} finally {
    $env:APPDATA = $oldAppData
    $env:SDL_VIDEODRIVER = $oldVideo
    $env:SDL_AUDIODRIVER = $oldAudio
    Remove-Item -Recurse -Force $preTmp -ErrorAction SilentlyContinue
    Remove-Item -Recurse -Force __pycache__ -ErrorAction SilentlyContinue
}

& $py -m PyInstaller --noconfirm --clean --onefile --windowed `
  --name TowerDefense --icon icon.ico --add-data "icon.ico;." `
  --exclude-module numpy --exclude-module PIL --exclude-module tkinter `
  --exclude-module unittest --exclude-module pydoc --exclude-module email `
  --exclude-module http --exclude-module xml --exclude-module test `
  td_game.py

Copy-Item 'dist\TowerDefense.exe' '.\TowerDefense.exe' -Force
Remove-Item -Recurse -Force build, dist, __pycache__ -ErrorAction SilentlyContinue
Write-Host "打包完成: TowerDefense.exe"