#Requires -Version 5.1
<#
  Копирует Unity Player.log, написанный во время сессии, и редактирует его.
  В capture.json кладёт относительные имена файлов, не исходный путь (там имя пользователя).
#>
[CmdletBinding()]
param(
    [string]$SessionId = '',
    [string]$LogPath = ''
)

$ErrorActionPreference = 'Stop'
try { [Console]::OutputEncoding = [System.Text.Encoding]::UTF8 } catch {}

function Get-PythonLauncher {
    $py = Get-Command py -ErrorAction SilentlyContinue
    if ($py) { return @('py', '-3') }
    $python = Get-Command python -ErrorAction SilentlyContinue
    if ($python) { return @('python') }
    return $null
}

function Invoke-Redact([string[]]$Launcher, [string]$InputPath, [string]$OutputPath, [string]$StatsPath) {
    $script = Join-Path $PSScriptRoot 'redact_log.py'
    if ($Launcher[0] -eq 'py') {
        & py -3 $script --input $InputPath --output $OutputPath --stats $StatsPath --user $env:USERNAME --computer $env:COMPUTERNAME
    } else {
        & $Launcher[0] $script --input $InputPath --output $OutputPath --stats $StatsPath --user $env:USERNAME --computer $env:COMPUTERNAME
    }
    if ($LASTEXITCODE -ne 0) {
        throw ("redact_log.py завершился с кодом " + $LASTEXITCODE)
    }
}

$BetaRoot = Split-Path -Parent $PSScriptRoot
$SessionsRoot = Join-Path $BetaRoot 'sessions'
if (-not $SessionId) {
    $latest = Get-ChildItem -LiteralPath $SessionsRoot -Directory -ErrorAction SilentlyContinue |
        Where-Object { Test-Path -LiteralPath (Join-Path $_.FullName 'session.json') } |
        Sort-Object Name -Descending |
        Select-Object -First 1
    if (-not $latest) {
        Write-Output 'Нет ни одной сессии. Сначала Start-Session.ps1.'
        exit 2
    }
    $SessionId = $latest.Name
}

$sessionDir = Join-Path $SessionsRoot $SessionId
$sessionFile = Join-Path $sessionDir 'session.json'
if (-not (Test-Path -LiteralPath $sessionFile)) {
    Write-Output ("Нет " + $sessionFile)
    exit 2
}

$sessionBytes = [System.IO.File]::ReadAllBytes($sessionFile)
$sessionText = [System.Text.Encoding]::UTF8.GetString($sessionBytes)
$session = $sessionText | ConvertFrom-Json
$started = [DateTimeOffset]::Parse([string]$session.started_at)
$threshold = $started.AddMinutes(-2).LocalDateTime

$python = Get-PythonLauncher
if (-not $python) {
    Write-Output 'Не найден py -3 и python. Поставь Python 3 с python.org, с галкой Add to PATH. См. README, раздел про установку.'
    exit 2
}

$rawDir = Join-Path $sessionDir 'logs\raw'
$redDir = Join-Path $sessionDir 'logs\redacted'
New-Item -ItemType Directory -Force -Path $rawDir | Out-Null
New-Item -ItemType Directory -Force -Path $redDir | Out-Null

$sources = New-Object System.Collections.Generic.List[System.IO.FileInfo]
if ($LogPath) {
    if (-not (Test-Path -LiteralPath $LogPath)) {
        Write-Output ("Нет файла -LogPath " + $LogPath)
        exit 2
    }
    $sources.Add((Get-Item -LiteralPath $LogPath))
} else {
    $low = Join-Path $env:USERPROFILE 'AppData\LocalLow'
    if (-not (Test-Path -LiteralPath $low)) {
        Write-Output ("Нет " + $low)
        exit 3
    }
    Write-Output 'Ищу Player.log и Player-prev.log в AppData\LocalLow. Это может занять минуту.'
    # -Filter, не -Include: у -Include без звёздочки в пути Windows PowerShell 5.1 молча ничего не находит.
    $found = @(Get-ChildItem -LiteralPath $low -Recurse -File -Filter 'Player*.log' -ErrorAction SilentlyContinue |
        Where-Object { $_.Name -eq 'Player.log' -or $_.Name -eq 'Player-prev.log' })
    foreach ($file in $found) {
        if ($file.LastWriteTime -ge $threshold) { $sources.Add($file) }
    }
    if ($sources.Count -eq 0) {
        Write-Output 'За время сессии лог не обновлялся. Свежие Player.log (игра могла писать в другую папку):'
        $recent = $found | Sort-Object LastWriteTime -Descending | Select-Object -First 8
        if (-not $recent) { Write-Output '  в LocalLow логов Unity нет.' }
        foreach ($file in $recent) {
            Write-Output ("  " + $file.LastWriteTime.ToString('yyyy-MM-dd HH:mm:ss') + "  " + $file.FullName)
        }
        Write-Output 'Если нужный файл в списке, повтори с -LogPath "полный\путь\Player.log".'
        Write-Output 'Чужой путь в capture.json не записываю.'
    }
}

$captured = New-Object System.Collections.Generic.List[object]
$index = 0
foreach ($file in $sources) {
    $index += 1
    $company = ''
    $product = ''
    if ($file.Directory) { $product = [string]$file.Directory.Name }
    if ($file.Directory -and $file.Directory.Parent) { $company = [string]$file.Directory.Parent.Name }
    $hint = ($company + '_' + $product)
    if ($env:USERNAME) {
        $hint = [regex]::Replace($hint, [regex]::Escape($env:USERNAME), 'user', 'IgnoreCase')
    }
    $hint = [regex]::Replace($hint, '[^\w\-]+', '_')
    $leaf = '{0:d2}_{1}_{2}' -f $index, $hint, $file.Name
    $rawDest = Join-Path $rawDir $leaf
    $redDest = Join-Path $redDir $leaf
    $statsPath = $redDest + '.stats.json'
    Copy-Item -LiteralPath $file.FullName -Destination $rawDest -Force
    Invoke-Redact $python $rawDest $redDest $statsPath
    $statsText = [System.Text.Encoding]::UTF8.GetString([System.IO.File]::ReadAllBytes($statsPath))
    $stats = $statsText | ConvertFrom-Json
    $captured.Add([pscustomobject]@{
        file         = ('logs/redacted/' + $leaf)
        bytes        = (Get-Item -LiteralPath $redDest).Length
        source_mtime = $file.LastWriteTime.ToString('o')
        redact_stats = $stats
    })
    Write-Output ("Лог снят и отредактирован: logs\redacted\" + $leaf)
}

$status = 'missing'
if ($captured.Count -gt 0) { $status = 'found' }
$capture = [pscustomobject]@{
    session_id = $SessionId
    ended_at   = (Get-Date).ToString('o')
    log_status = $status
    logs       = $captured
}
$json = ConvertTo-Json -InputObject $capture -Depth 8
$utf8 = New-Object System.Text.UTF8Encoding $false
[System.IO.File]::WriteAllText((Join-Path $sessionDir 'capture.json'), $json, $utf8)

Write-Output ("capture.json: " + $status)
Write-Output 'Сырой лог лежит в logs\raw. Его не коммитить, не кидать в чат и не прикладывать к отчёту рекрутёру.'
Write-Output 'Дальше заполни bugs.json (образец schema\bug.example.json) и собери отчёт:'
Write-Output ("  py -3 .\scripts\build_report.py .\sessions\" + $SessionId)
if ($status -eq 'missing') { exit 3 }
exit 0
