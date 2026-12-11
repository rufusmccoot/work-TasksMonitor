$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)
$rows = @(Get-ScheduledTask -TaskPath '\Mine\' | ForEach-Object {
    $task = $_
    $info = $task | Get-ScheduledTaskInfo
    [ordered]@{
        name = $task.TaskName
        state = [string]$task.State
        lastRun = if ($null -ne $info.LastRunTime) { $info.LastRunTime.ToString('o') } else { $null }
        nextRun = if ($null -ne $info.NextRunTime) { $info.NextRunTime.ToString('o') } else { $null }
        lastResult = [long]$info.LastTaskResult
        missedRuns = $info.NumberOfMissedRuns
        xml = Export-ScheduledTask -TaskName $task.TaskName -TaskPath '\Mine\'
    }
})
ConvertTo-Json -InputObject $rows -Depth 4 -Compress
