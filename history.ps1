param([Parameter(Mandatory=$true)][string]$TaskName)
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)
if ($TaskName.Contains('\') -or $TaskName.Contains('/')) { throw 'Invalid task name' }
$null = Get-ScheduledTask -TaskPath '\Mine\' -TaskName $TaskName
$logName = 'Microsoft-Windows-TaskScheduler/Operational'
$log = Get-WinEvent -ListLog $logName
if (-not $log.IsEnabled) {
    @{available=$false; message='Task Scheduler history is disabled in Windows. No history settings were changed.'; events=@()} | ConvertTo-Json -Compress
    exit
}
# Filter in the event service, including only this exact Mine task.
$fullName = '\Mine\' + $TaskName
if ($fullName.Contains("'")) { throw 'History unavailable for task names containing an apostrophe.' }
$filter = "*[System[TimeCreated[timediff(@SystemTime) <= 2592000000]]] and *[EventData[Data[@Name='TaskName']='$fullName']]"
$events = @(Get-WinEvent -LogName $logName -FilterXPath $filter -MaxEvents 40 -ErrorAction SilentlyContinue | ForEach-Object {
    @{id=$_.Id; time=$_.TimeCreated.ToString('o'); level=$_.LevelDisplayName; message=$_.Message}
})
@{available=$true;message='Up to 40 events from the last 30 days.';events=$events} | ConvertTo-Json -Depth 4 -Compress
