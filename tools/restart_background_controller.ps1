$ErrorActionPreference = 'Stop'
$project = Split-Path -Parent $PSScriptRoot
$python = Join-Path $project '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $python)) { $python = Join-Path (Split-Path -Parent $project) '.venv\Scripts\python.exe' }
& $python (Join-Path $PSScriptRoot 'restart_controller.py')
if ($LASTEXITCODE -ne 0) { throw 'Controller restart failed; inspect the diagnostic above.' }
