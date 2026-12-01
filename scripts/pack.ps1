# 打包：把带引擎的插件压成 tgz，并单独留一份引擎 EXE 供排查
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
$Dist = Join-Path $Root "dist"
$Version = (Get-Content (Join-Path $Root "dsh-plugin\package.json") -Raw | ConvertFrom-Json).version

New-Item -ItemType Directory -Force -Path $Dist | Out-Null

# 1) 插件包（engine\litradar-engine.exe 由 PyInstaller 产出，需先构建）
Push-Location (Join-Path $Root "dsh-plugin")
try {
  & npm.cmd pack --pack-destination $Dist
  if ($LASTEXITCODE -ne 0) { throw "npm pack 失败" }
} finally { Pop-Location }

# 2) 引擎单独一份，方便排查
$Engine = Join-Path $Root "dsh-plugin\engine\litradar-engine.exe"
if (Test-Path $Engine) {
  Copy-Item $Engine (Join-Path $Dist "litradar-engine.exe") -Force
}

Get-ChildItem $Dist -File | Select-Object Name, @{n = "MB"; e = { [math]::Round($_.Length / 1MB, 2) } } | Format-Table -AutoSize | Out-String
