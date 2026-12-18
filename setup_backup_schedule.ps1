# Review first. Prints a preview unless -Register is explicitly supplied.
[CmdletBinding(SupportsShouldProcess)]
param(
    [ValidateSet("daily","weekly","monthly")] [string]$Schedule = "daily",
    [ValidatePattern('^([01][0-9]|2[0-3]):[0-5][0-9]$')] [string]$At = "21:00",
    [ValidateSet("MON","TUE","WED","THU","FRI","SAT","SUN")] [string]$Weekday = "SUN",
    [ValidateRange(1,28)] [int]$MonthDay = 1,
    [switch]$Register
)
$ErrorActionPreference="Stop"
$python = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot ".venv\Scripts\python.exe")).Path
$script = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot "backup_manager.py")).Path
$name = "AttendTrack-Backup-$Schedule"
$task = '"{0}" "{1}" create --schedule {2}' -f $python,$script,$Schedule
Write-Output "Task $name at $At local Windows time. Current user must be signed in."
Write-Output $task
if ($Register -and $PSCmdlet.ShouldProcess($name,"Register a Windows backup task")) {
    if (Get-ScheduledTask -TaskName $name -ErrorAction SilentlyContinue) { throw "Task already exists. Review it in Task Scheduler." }
    # Use an XML action to preserve paths containing spaces in Windows PowerShell 5.
    $time = [datetime]::Today.Add([TimeSpan]::Parse($At)).ToString("yyyy-MM-ddTHH:mm:ss")
    $days = @{MON="Monday";TUE="Tuesday";WED="Wednesday";THU="Thursday";FRI="Friday";SAT="Saturday";SUN="Sunday"}
    $trigger = switch ($Schedule) {
        daily { '<ScheduleByDay><DaysInterval>1</DaysInterval></ScheduleByDay>' }
        weekly { "<ScheduleByWeek><WeeksInterval>1</WeeksInterval><DaysOfWeek><$($days[$Weekday])/></DaysOfWeek></ScheduleByWeek>" }
        monthly { "<ScheduleByMonth><DaysOfMonth><Day>$MonthDay</Day></DaysOfMonth><Months><January/><February/><March/><April/><May/><June/><July/><August/><September/><October/><November/><December/></Months></ScheduleByMonth>" }
    }
    $sid = [Security.Principal.WindowsIdentity]::GetCurrent().User.Value
    $exeXml = [Security.SecurityElement]::Escape($python)
    $scriptXml = [Security.SecurityElement]::Escape($script)
    $xml = @"
<Task version="1.2" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">
<Triggers><CalendarTrigger><StartBoundary>$time</StartBoundary><Enabled>true</Enabled>$trigger</CalendarTrigger></Triggers>
<Principals><Principal id="Author"><UserId>$sid</UserId><LogonType>InteractiveToken</LogonType><RunLevel>LeastPrivilege</RunLevel></Principal></Principals>
<Settings><MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy><StartWhenAvailable>true</StartWhenAvailable></Settings>
<Actions Context="Author"><Exec><Command>$exeXml</Command><Arguments>"$scriptXml" create --schedule $Schedule</Arguments></Exec></Actions>
</Task>
"@
    Register-ScheduledTask -TaskName $name -Xml $xml
}
