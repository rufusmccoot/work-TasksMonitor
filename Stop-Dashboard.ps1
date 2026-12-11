param([ValidateRange(1,65535)][int]$Port = 8765)
$ErrorActionPreference = 'Stop'
$scriptPath = [regex]::Escape((Join-Path $PSScriptRoot 'server.py'))
# Match this exact script argument, not other Python apps or another workspace.
$scriptArgument = '(?i)(?:^|\s)"?' + $scriptPath + '"?(?=\s|$)'
$stopped = 0
Get-CimInstance Win32_Process -Filter "Name='python.exe' OR Name='pythonw.exe'" | ForEach-Object {
    if ($_.CommandLine -match $scriptArgument) {
        $configuredPort = 8765
        if ($_.CommandLine -match '(?:^|\s)--port(?:\s+|=)(\d+)(?=\s|$)') { $configuredPort = [int]$Matches[1] }
        if ($configuredPort -eq $Port) {
            Stop-Process -Id $_.ProcessId -ErrorAction Stop
            Write-Output "Stopped dashboard process $($_.ProcessId)."
            $stopped++
        }
    }
}
if ($stopped -eq 0) { Write-Output "No dashboard process found for port $Port in this workspace." }
