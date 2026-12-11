param([ValidateRange(1,65535)][int]$Port = 8765, [switch]$NoBrowser, [switch]$Foreground)
$ErrorActionPreference = 'Stop'
$python = (Get-Command python -ErrorAction Stop).Source
$serverScript = Join-Path $PSScriptRoot 'server.py'
$launchArguments = @('"' + $serverScript + '"', '--port', [string]$Port)
if (-not $NoBrowser) { $launchArguments += '--open-browser' }
if ($Foreground) {
    $foregroundArguments = @($serverScript, '--port', [string]$Port)
    if (-not $NoBrowser) { $foregroundArguments += '--open-browser' }
    & $python @foregroundArguments
    exit $LASTEXITCODE
}
$pythonw = Join-Path (Split-Path $python) 'pythonw.exe'
if (-not (Test-Path -LiteralPath $pythonw)) { throw "Cannot find pythonw.exe beside Python: $pythonw" }
$dashboard = Start-Process -FilePath $pythonw -ArgumentList $launchArguments -WorkingDirectory $PSScriptRoot -WindowStyle Hidden -PassThru
Start-Sleep -Milliseconds 800
if ($dashboard.HasExited) { throw 'The dashboard did not start. Check dashboard.stderr.log; another instance may already be using this port.' }
Write-Output "Dashboard running in the background (PID $($dashboard.Id)): http://127.0.0.1:$Port"
