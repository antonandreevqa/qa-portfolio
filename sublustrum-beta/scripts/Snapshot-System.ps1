#Requires -Version 5.1
<#
  Снимок настроек игры и состояния системы в начале и в конце сессии.

  -Phase start : sessions\<id>\system-start.json
  -Phase stop  : sessions\<id>\system-stop.json + журналы Windows за время сессии:
                 сводка (время, источник, код, уровень — без текста) в system-stop.json,
                 полный текст — в logs\raw\winevents.json (там может быть имя ПК, наружу не выносить).

  Настройки игры — PlayerPrefs из HKCU\Software\Brickworks\Sublustrum Playtest, без идентификаторов
  (unity.*, *_id, session, consent, analytics, platform_*). Имя ПК и пользователя в json не пишутся.
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory)] [string]$SessionId,
    [Parameter(Mandatory)] [ValidateSet('start', 'stop')] [string]$Phase
)
$ErrorActionPreference = 'Stop'
try { [Console]::OutputEncoding = [System.Text.Encoding]::UTF8 } catch {}
$Beta = Split-Path -Parent $PSScriptRoot
$Sess = Join-Path $Beta "sessions\$SessionId"
if (-not (Test-Path -LiteralPath $Sess)) { Write-Output "Нет папки $Sess"; exit 2 }

function Get-Reg([string]$Path, [string]$Name) {
    try { return (Get-ItemProperty -LiteralPath $Path -Name $Name -ErrorAction Stop).$Name } catch { return $null }
}

# настройки игры
$prefs = [ordered]@{}
$key = 'HKCU:\Software\Brickworks\Sublustrum Playtest'
if (Test-Path -LiteralPath $key) {
    $item = Get-Item -LiteralPath $key
    foreach ($raw in ($item.GetValueNames() | Sort-Object)) {
        if ($raw -match '^(unity|Unity)|_id_h|installation|session|consent|analytics|platform_|cloud') { continue }
        $name = $raw -replace '_h\d+$', ''
        $v = $item.GetValue($raw)
        if ($v -is [byte[]]) { $v = [Text.Encoding]::UTF8.GetString($v).TrimEnd([char]0) }
        $prefs[$name] = $v
    }
}

# система
$scheme = (powercfg /getactivescheme) -join ' '
$plan = if ($scheme -match '\((.+)\)') { $Matches[1] } else { $scheme }
$hags = Get-Reg 'HKLM:\SYSTEM\CurrentControlSet\Control\GraphicsDrivers' 'HwSchMode'
$gameMode = Get-Reg 'HKCU:\Software\Microsoft\GameBar' 'AutoGameModeEnabled'
$dxUser = Get-Reg 'HKCU:\Software\Microsoft\DirectX\UserGpuPreferences' 'DirectXUserGlobalSettings'
$gpus = @()
$cls = 'HKLM:\SYSTEM\CurrentControlSet\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}'
foreach ($k in (Get-ChildItem -LiteralPath $cls -ErrorAction SilentlyContinue | Where-Object { $_.PSChildName -match '^\d{4}$' })) {
    $desc = Get-Reg $k.PSPath 'DriverDesc'
    if (-not $desc) { continue }
    $mem = Get-Reg $k.PSPath 'HardwareInformation.qwMemorySize'
    $gpus += [ordered]@{ name = $desc; driver = (Get-Reg $k.PSPath 'DriverVersion');
                         dedicated_mb = if ($mem) { [math]::Round([double]$mem / 1MB) } else { $null } }
}
$vc = Get-CimInstance Win32_VideoController | Select-Object -First 1
$snap = [ordered]@{
    phase = $Phase
    at = (Get-Date).ToString('yyyy-MM-ddTHH:mm:ss.fffzzz')
    game_prefs = $prefs
    power_plan = $plan
    hags = switch ($hags) { 2 { 'on' } 1 { 'off' } default { 'not set' } }
    game_mode = switch ($gameMode) { 0 { 'off' } 1 { 'on' } default { 'default (on)' } }
    directx_user_settings = $dxUser
    refresh_hz = $vc.CurrentRefreshRate
    gpus = $gpus
}

if ($Phase -eq 'stop') {
    $sj = Get-Content -LiteralPath (Join-Path $Sess 'session.json') -Raw -Encoding UTF8 | ConvertFrom-Json
    $since = [datetime]::Parse($sj.started_at)
    $ev = @()
    foreach ($log in 'System', 'Application') {
        try {
            $ev += Get-WinEvent -FilterHashtable @{ LogName = $log; Level = 1, 2, 3; StartTime = $since } -ErrorAction Stop
        } catch {}
    }
    $ev = $ev | Sort-Object TimeCreated
    $snap['windows_events'] = @($ev | ForEach-Object {
        [ordered]@{ at = $_.TimeCreated.ToString('yyyy-MM-ddTHH:mm:ss.fffzzz'); log = $_.LogName;
                    provider = $_.ProviderName; id = $_.Id; level = $_.LevelDisplayName }
    })
    $flags = @()
    if ($ev | Where-Object { $_.ProviderName -eq 'Display' -and $_.Id -eq 4101 }) { $flags += 'сброс драйвера видеокарты (Display 4101)' }
    if ($ev | Where-Object { $_.ProviderName -like '*WHEA*' }) { $flags += 'аппаратная ошибка (WHEA)' }
    if ($ev | Where-Object { $_.ProviderName -eq 'Application Error' -and $_.Message -like '*Sublustrum*' }) { $flags += 'падение Sublustrum (Application Error)' }
    $snap['windows_event_flags'] = $flags
    $rawDir = Join-Path $Sess 'logs\raw'
    New-Item -ItemType Directory -Force -Path $rawDir | Out-Null
    $full = @($ev | ForEach-Object { [ordered]@{ at = $_.TimeCreated.ToString('o'); log = $_.LogName; provider = $_.ProviderName; id = $_.Id; level = $_.LevelDisplayName; message = $_.Message } })
    [IO.File]::WriteAllText((Join-Path $rawDir 'winevents.json'), (ConvertTo-Json $full -Depth 4), (New-Object Text.UTF8Encoding $false))
}

$out = Join-Path $Sess "system-$Phase.json"
[IO.File]::WriteAllText($out, (ConvertTo-Json $snap -Depth 5), (New-Object Text.UTF8Encoding $false))
Write-Output "$out"
Write-Output ("настроек игры: {0}; план питания: {1}; HAGS: {2}; Game Mode: {3}" -f $prefs.Count, $plan, $snap.hags, $snap.game_mode)
if ($Phase -eq 'stop') { Write-Output ("событий Windows за сессию: {0}; флаги: {1}" -f $snap.windows_events.Count, ($snap.windows_event_flags -join '; ')) }
