$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$python = Join-Path $root '.venv\Scripts\pythonw.exe'
if (-not (Test-Path -LiteralPath $python)) { $python = Join-Path (Split-Path -Parent $root) '.venv\Scripts\pythonw.exe' }
$controller = Join-Path $root 'runtime\watchdog.py'
foreach ($required in @($python, $controller)) {
    if (-not (Test-Path -LiteralPath $required -PathType Leaf)) { throw "Missing startup dependency: $required" }
}
$startup = [Environment]::GetFolderPath('Startup')
$shortcutPath = Join-Path $startup 'Fortnite Chroma Automatic.lnk'
if (Test-Path -LiteralPath $shortcutPath) {
    $backup = Join-Path $root ('backups\startup-' + (Get-Date -Format 'yyyyMMddTHHmmssfff'))
    New-Item -ItemType Directory -Path $backup -Force | Out-Null
    Copy-Item -LiteralPath $shortcutPath -Destination $backup
}
$shell = New-Object -ComObject WScript.Shell
$shortcut = $shell.CreateShortcut($shortcutPath)
$shortcut.TargetPath = $python
$shortcut.Arguments = '"' + $controller + '"'
$shortcut.WorkingDirectory = $root
$shortcut.Description = 'Automatic Fortnite Chroma lighting; launches and recovers the controller when Fortnite runs.'
$shortcut.WindowStyle = 7
$shortcut.Save()
$readback = $shell.CreateShortcut($shortcutPath)
if ($readback.TargetPath -ne $python -or $readback.Arguments -ne $shortcut.Arguments) { throw 'Startup shortcut verification failed' }
# Windows may retain a disabled flag for an existing Startup shortcut.
$approvalKey = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved\StartupFolder'
$approvalName = Split-Path -Leaf $shortcutPath
$approval = Get-ItemProperty -LiteralPath $approvalKey -ErrorAction SilentlyContinue
$oldApproval = if ($null -ne $approval -and $null -ne $approval.PSObject.Properties[$approvalName]) { $approval.PSObject.Properties[$approvalName].Value } else { $null }
if ($null -ne $oldApproval -and $oldApproval[0] -ne 2) {
    $backup = Join-Path $root ('backups\startup-approval-' + (Get-Date -Format 'yyyyMMddTHHmmssfff') + '.json')
    New-Item -ItemType Directory -Path (Split-Path -Parent $backup) -Force | Out-Null
    @{name=$approvalName; bytes=@($oldApproval)} | ConvertTo-Json | Set-Content -LiteralPath $backup
    $enabled = New-Object byte[] 12
    $enabled[0] = 2
    Set-ItemProperty -LiteralPath $approvalKey -Name $approvalName -Value $enabled
}
Start-Process -FilePath $python -ArgumentList ('"' + $controller + '"') -WorkingDirectory $root -WindowStyle Hidden
@{shortcut=$shortcutPath; target=$readback.TargetPath; arguments=$readback.Arguments; verified=$true} | ConvertTo-Json
