param(
    [Parameter(Mandatory)] [string]$Source,
    [Parameter(Mandatory)] [string]$PawnSetup,
    [Parameter(Mandatory)] [string]$Log,
    [Parameter(Mandatory)] [string]$UserName
)
$ErrorActionPreference = 'Stop'
function Note($m) { Add-Content -LiteralPath $Log -Value ("{0:HH:mm:ss} {1}" -f (Get-Date), $m) -Encoding UTF8 }
try {
    $dst = Join-Path $env:ProgramFiles 'LibreHardwareMonitor'
    Get-Process LibreHardwareMonitor -ErrorAction SilentlyContinue | Stop-Process -Force
    New-Item -ItemType Directory -Force -Path $dst | Out-Null
    Copy-Item -Path (Join-Path $Source '*') -Destination $dst -Recurse -Force
    Note "copied to $dst"

    $cfg = @'
<?xml version="1.0" encoding="utf-8"?>
<configuration>
  <appSettings>
    <add key="runWebServerMenuItem" value="false" />
    <add key="listenerIp" value="127.0.0.1" />
    <add key="listenerPort" value="8085" />
    <add key="authenticationEnabled" value="false" />
    <add key="startMinMenuItem" value="true" />
    <add key="minTrayMenuItem" value="true" />
    <add key="minCloseMenuItem" value="true" />
    <add key="updateIntervalMenuItem" value="2" />
    <add key="cpuMenuItem" value="true" />
    <add key="mainboardMenuItem" value="false" />
    <add key="gpuMenuItem" value="false" />
    <add key="ramMenuItem" value="false" />
    <add key="hddMenuItem" value="false" />
    <add key="nicMenuItem" value="false" />
    <add key="psuMenuItem" value="false" />
    <add key="batteryMenuItem" value="false" />
    <add key="fanControllerMenuItem" value="false" />
    <add key="powerMonitorMenuItem" value="false" />
    <add key="logSensorsMenuItem" value="true" />
    <add key="loggingInterval" value="0" />
    <add key="logger.fileRotation" value="1" />
  </appSettings>
</configuration>
'@
    Set-Content -LiteralPath (Join-Path $dst 'LibreHardwareMonitor.config') -Value $cfg -Encoding UTF8
    Note 'config written'

    netsh http delete urlacl url=http://+:8085/ | Out-Null
    Note "urlacl removed: $LASTEXITCODE"
    if ($PawnSetup -ne 'skip') {
    $p = Start-Process -FilePath $PawnSetup -ArgumentList '-install','-silent' -Wait -PassThru
    Note "pawnio exit $($p.ExitCode)"
    }

    $exe = Join-Path $dst 'LibreHardwareMonitor.exe'
    $clean = "Get-ChildItem -LiteralPath '$dst' -Filter 'LibreHardwareMonitorLog-*.csv' | Where-Object { `$_.LastWriteTime -lt (Get-Date).AddDays(-2) } | Remove-Item -Force"
    $action = @(
      (New-ScheduledTaskAction -Execute 'powershell.exe' -Argument "-NoProfile -WindowStyle Hidden -Command `"$clean`""),
      (New-ScheduledTaskAction -Execute $exe -WorkingDirectory $dst)
    )
    $trigger = New-ScheduledTaskTrigger -AtLogOn -User $UserName
    $principal = New-ScheduledTaskPrincipal -UserId $UserName -LogonType Interactive -RunLevel Highest
    $settings = New-ScheduledTaskSettingsSet -ExecutionTimeLimit ([TimeSpan]::Zero) -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
    Register-ScheduledTask -TaskName 'LibreHardwareMonitor' -Action $action -Trigger $trigger -Principal $principal -Settings $settings -Force | Out-Null
    Note 'task registered'
    Start-ScheduledTask -TaskName 'LibreHardwareMonitor'
    Note 'task started'
    Note 'DONE'
} catch {
    Note "ERROR $($_.Exception.Message)"
}
