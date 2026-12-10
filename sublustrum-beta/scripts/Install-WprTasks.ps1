#Requires -Version 5.1
<#
  Один раз, от администратора: задачи планировщика для Windows Performance Recorder.
  WPR требует прав администратора; задачи дают запускать и останавливать трассу без окна UAC.

    Sublustrum-WPR-Start  — wpr -start CPU -start GPU -start DiskIO -filemode (временные файлы на F:)
    Sublustrum-WPR-Stop   — wpr -stop F:\sublustrum-video\wpr\last.etl
    Sublustrum-WPR-Cancel — wpr -cancel

  Запуск задачи: schtasks /run /tn Sublustrum-WPR-Start. Ход — в F:\sublustrum-video\wpr\wpr.log.
#>
param(
    [Parameter(Mandatory)] [string]$UserName,
    [Parameter(Mandatory)] [string]$Log,
    [string]$Dir = 'F:\sublustrum-video\wpr'
)
$ErrorActionPreference = 'Stop'
function Note($m) { Add-Content -LiteralPath $Log -Value ("{0:HH:mm:ss} {1}" -f (Get-Date), $m) -Encoding UTF8 }
try {
    New-Item -ItemType Directory -Force -Path $Dir | Out-Null
    $wlog = Join-Path $Dir 'wpr.log'
    $cmds = @{
        'Sublustrum-WPR-Start'  = "wpr.exe -start CPU -start GPU -start DiskIO -filemode -recordtempto `"$Dir`" >> `"$wlog`" 2>&1"
        'Sublustrum-WPR-Stop'   = "wpr.exe -stop `"$Dir\last.etl`" >> `"$wlog`" 2>&1"
        'Sublustrum-WPR-Cancel' = "wpr.exe -cancel >> `"$wlog`" 2>&1"
    }
    $principal = New-ScheduledTaskPrincipal -UserId $UserName -LogonType Interactive -RunLevel Highest
    $settings = New-ScheduledTaskSettingsSet -ExecutionTimeLimit (New-TimeSpan -Minutes 30) -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -MultipleInstances IgnoreNew
    foreach ($name in $cmds.Keys) {
        $action = New-ScheduledTaskAction -Execute 'cmd.exe' -Argument ("/c " + $cmds[$name]) -WorkingDirectory $Dir
        Register-ScheduledTask -TaskName $name -Action $action -Principal $principal -Settings $settings -Force | Out-Null
        Note "registered $name"
    }
    Note 'DONE'
} catch {
    Note "ERROR $($_.Exception.Message)"
}
