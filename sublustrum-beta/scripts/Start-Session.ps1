#Requires -Version 5.1
<#
  Папка сессии, session.json и пустой bugs.json.
  Игру не запускает. Имя компьютера и имя пользователя Windows в файл не пишет.
#>
[CmdletBinding()]
param(
    [string]$Charter = '',
    [string]$Language = '',
    [string]$Preset = '',
    [string]$Dlss = '',
    [string]$Resolution = '',
    [string]$AudioOut = '',
    [string]$BuildId = '',
    [string]$Notes = ''
)

$ErrorActionPreference = 'Stop'
try { [Console]::OutputEncoding = [System.Text.Encoding]::UTF8 } catch {}

function Read-TextFile([string]$Path) {
    $bytes = [System.IO.File]::ReadAllBytes($Path)
    if ($bytes.Length -ge 2 -and $bytes[0] -eq 255 -and $bytes[1] -eq 254) {
        return [System.Text.Encoding]::Unicode.GetString($bytes)
    }
    if ($bytes.Length -ge 3 -and $bytes[0] -eq 239 -and $bytes[1] -eq 187 -and $bytes[2] -eq 191) {
        return [System.Text.Encoding]::UTF8.GetString($bytes, 3, $bytes.Length - 3)
    }
    return [System.Text.Encoding]::UTF8.GetString($bytes)
}

$BetaRoot = Split-Path -Parent $PSScriptRoot
$AspectPath = Join-Path $BetaRoot 'aspects.json'
if (-not (Test-Path -LiteralPath $AspectPath)) {
    Write-Output ("Не найден " + $AspectPath)
    exit 2
}

$aspects = @(Read-TextFile $AspectPath | ConvertFrom-Json)
$valid = New-Object System.Collections.Generic.List[string]
foreach ($aspect in $aspects) {
    foreach ($id in @($aspect.charters)) {
        if (-not $valid.Contains([string]$id)) { $valid.Add([string]$id) }
    }
}

if (-not $Charter) {
    Write-Output 'Нужен -Charter. Список:'
    foreach ($id in $valid) {
        $file = Join-Path $BetaRoot ("charters\" + $id + ".md")
        Write-Output ("  " + $id + "  " + $file)
    }
    Write-Output '00-regressions — не сессия, а список их уже сделанных правок.'
    exit 2
}

if ($Charter -eq '00-regressions') {
    Write-Output '00-regressions — список регрессий, не сессия. Возьми чартер 01-cold-start … 10-stability.'
    exit 2
}

if (-not $valid.Contains($Charter)) {
    Write-Output ("Неизвестный чартер " + $Charter)
    Write-Output ("Допустимо: " + ($valid -join ', '))
    exit 2
}

$charterFile = Join-Path $BetaRoot ("charters\" + $Charter + ".md")
if (-not (Test-Path -LiteralPath $charterFile)) {
    Write-Output ("Нет файла чартера " + $charterFile)
    exit 2
}

function Get-CimSafe([string]$ClassName) {
    try { return @(Get-CimInstance -ClassName $ClassName -ErrorAction Stop) }
    catch { return @() }
}

$osInfo = Get-CimSafe 'Win32_OperatingSystem' | Select-Object -First 1
$cpu = Get-CimSafe 'Win32_Processor' | Select-Object -First 1
$cs = Get-CimSafe 'Win32_ComputerSystem' | Select-Object -First 1
$gpuList = New-Object System.Collections.Generic.List[string]
foreach ($gpu in @(Get-CimSafe 'Win32_VideoController')) {
    $name = [string]$gpu.Name
    $driver = [string]$gpu.DriverVersion
    if ($name -and $driver) { $gpuList.Add("$name; driver $driver") }
    elseif ($name) { $gpuList.Add($name) }
}
$audioList = New-Object System.Collections.Generic.List[string]
foreach ($device in @(Get-CimSafe 'Win32_SoundDevice')) {
    $audioName = [string]$device.Name
    if ($audioName) { $audioList.Add($audioName) }
}

$coverage = New-Object System.Collections.Generic.List[object]
foreach ($aspect in $aspects) {
    $state = 'not-run'
    if (@($aspect.charters) -contains $Charter) { $state = 'in-session' }
    $coverage.Add([pscustomobject]@{
        aspect = [string]$aspect.id
        title  = [string]$aspect.title
        state  = $state
    })
}

$ram = 0
if ($cs -and $cs.TotalPhysicalMemory) {
    $ram = [math]::Round(($cs.TotalPhysicalMemory / 1GB), 1)
}

$sessionId = Get-Date -Format 'yyyyMMdd-HHmmss'
$sessionDir = Join-Path $BetaRoot ("sessions\" + $sessionId)
if (Test-Path -LiteralPath $sessionDir) {
    $sessionId = $sessionId + '-2'
    $sessionDir = Join-Path $BetaRoot ("sessions\" + $sessionId)
}
New-Item -ItemType Directory -Path $sessionDir | Out-Null
New-Item -ItemType Directory -Path (Join-Path $sessionDir 'shots') | Out-Null
New-Item -ItemType Directory -Path (Join-Path $sessionDir 'logs') | Out-Null

$cpuName = ''
if ($cpu) { $cpuName = [string]$cpu.Name }
$osName = ''
if ($osInfo) { $osName = (([string]$osInfo.Caption) + ' ' + ([string]$osInfo.Version)).Trim() }

$doc = [ordered]@{
    session_id      = $sessionId
    charter         = $Charter
    started_at      = (Get-Date).ToString('o')
    steam_app_playtest = '4191280'
    steam_app_store = '4151300'
    build_id        = $BuildId
    language        = $Language
    preset          = $Preset
    dlss            = $Dlss
    resolution      = $Resolution
    audio_out       = $AudioOut
    audio_devices   = $audioList
    os              = $osName
    cpu             = $cpuName.Trim()
    ram_gb          = $ram
    gpus            = $gpuList
    fps_note        = ''
    hitch_note      = ''
    notes           = $Notes
    coverage        = $coverage
}

$json = ConvertTo-Json -InputObject $doc -Depth 8
$utf8 = New-Object System.Text.UTF8Encoding $false
[System.IO.File]::WriteAllText((Join-Path $sessionDir 'session.json'), $json, $utf8)
[System.IO.File]::WriteAllText((Join-Path $sessionDir 'bugs.json'), "[]`n", $utf8)

Write-Output ("Сессия: " + $sessionId)
Write-Output ("Папка: " + $sessionDir)
Write-Output ("Чартер: " + $charterFile)
Write-Output 'Имя ПК и имя пользователя в session.json не пишутся.'
Write-Output 'Дальше играй по чартеру. Кадры клади в shots. Потом:'
Write-Output ("  powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\Collect-Session.ps1 -SessionId " + $sessionId)
exit 0
