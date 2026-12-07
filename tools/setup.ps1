param([switch]$NoAutostart)

$ErrorActionPreference = 'Stop'
$project = Split-Path -Parent $PSScriptRoot
$python = Join-Path $project '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $python)) {
    & py -3.14 -m venv (Join-Path $project '.venv')
    if ($LASTEXITCODE -ne 0) { throw 'Install 64-bit Python 3.14 from python.org, then run setup again.' }
}
& $python -m pip install -r (Join-Path $project 'requirements.txt')
if ($LASTEXITCODE -ne 0) { throw 'Dependency installation failed.' }
$config = @{mcpServers=@{'razer-local'=@{command=$python;args=@((Join-Path $project 'runtime\server.py'));env=@{FORTNITE_CHROMA_HOME=$project}}}}
$json = $config | ConvertTo-Json -Depth 6
foreach ($name in @('.mcp.json','mcp.json')) {
    $destination = Join-Path $project $name
    if (Test-Path -LiteralPath $destination) {
        $backup = Join-Path $project ('backups\setup-' + (Get-Date -Format 'yyyyMMddTHHmmssfff'))
        New-Item -ItemType Directory -Path $backup -Force | Out-Null
        Copy-Item -LiteralPath $destination -Destination $backup
    }
    [IO.File]::WriteAllText($destination, $json)
}
Write-Host 'Dependencies and local MCP configuration are ready.'
if ($NoAutostart) { return }
& (Join-Path $PSScriptRoot 'install_autostart.ps1')
if ($LASTEXITCODE -ne 0) { throw 'Automatic startup installation failed.' }
Write-Host 'Automatic startup installed. Fortnite lighting starts whenever the game runs.'
