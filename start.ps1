param(
    [switch]$OpenBrowser,
    [ValidateRange(1, 65535)][int]$Port = 8000
)

$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
if (-not (Test-Path -LiteralPath '.venv/Scripts/python.exe')) {
    python -m venv .venv
    if ($LASTEXITCODE -ne 0) { throw '创建 Python 虚拟环境失败' }
}
& '.venv/Scripts/python.exe' -m pip install -r requirements.txt
if ($LASTEXITCODE -ne 0) { throw '依赖安装失败，请检查网络后重新运行' }
Write-Host "项目目录：$PSScriptRoot"
Write-Host "XPS 自动分峰：http://127.0.0.1:$Port/xps"
Write-Host '保持此窗口开启；按 Ctrl+C 停止服务。'
& '.venv/Scripts/python.exe' tools/serve_workbench.py --port $Port --open-browser ($OpenBrowser.IsPresent.ToString())
if ($LASTEXITCODE -ne 0) {
    throw "服务启动失败。若端口 $Port 已被占用，请关闭之前的启动窗口，或使用 -Port 指定其他端口。"
}
