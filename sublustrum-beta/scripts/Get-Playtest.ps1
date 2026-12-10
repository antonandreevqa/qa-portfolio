#Requires -Version 5.1
<#
  Есть ли в Steam плейтест Sublustrum (app 4191280) и какой у него buildid.
  Игру не запускает и ничего не скачивает.
#>
[CmdletBinding()]
param(
    [string]$SteamRoot = ''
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

function Get-SteamRootDefault {
    $reg = Get-ItemProperty -Path 'HKCU:\Software\Valve\Steam' -ErrorAction SilentlyContinue
    if ($reg -and $reg.SteamPath) {
        return ($reg.SteamPath -replace '/', '\')
    }
    $default = Join-Path ${env:ProgramFiles(x86)} 'Steam'
    if (Test-Path -LiteralPath $default) { return $default }
    return $null
}

function Get-LibraryPaths([string]$Root) {
    $paths = New-Object System.Collections.Generic.List[string]
    $vdf = Join-Path $Root 'steamapps\libraryfolders.vdf'
    if (Test-Path -LiteralPath $vdf) {
        $text = Read-TextFile $vdf
        foreach ($match in [regex]::Matches($text, '"path"\s+"([^"]+)"')) {
            $value = $match.Groups[1].Value -replace '\\\\', '\'
            if (-not $paths.Contains($value)) { $paths.Add($value) }
        }
    }
    if (-not $paths.Contains($Root)) { $paths.Insert(0, $Root) }
    return $paths
}

function Read-AcfField([string]$Text, [string]$Key) {
    $match = [regex]::Match($Text, '"' + [regex]::Escape($Key) + '"\s+"([^"]*)"')
    if ($match.Success) { return $match.Groups[1].Value }
    return ''
}

function Format-Unix([string]$Value) {
    if (-not $Value) { return '' }
    $number = 0L
    if (-not [int64]::TryParse($Value, [ref]$number)) { return $Value }
    try {
        return [DateTimeOffset]::FromUnixTimeSeconds($number).ToLocalTime().ToString('yyyy-MM-dd HH:mm')
    } catch {
        return $Value
    }
}

if (-not $SteamRoot) { $SteamRoot = Get-SteamRootDefault }
if (-not $SteamRoot -or -not (Test-Path -LiteralPath $SteamRoot)) {
    Write-Output 'Steam не найден. Запусти так: .\scripts\Get-Playtest.ps1 -SteamRoot D:\Steam'
    exit 2
}

Write-Output ("Steam: " + $SteamRoot)
$libraries = Get-LibraryPaths $SteamRoot
$apps = @(
    @{ Id = '4191280'; Role = 'плейтест' },
    @{ Id = '4151300'; Role = 'страница магазина' }
)

$playtestInstalled = $false
foreach ($app in $apps) {
    $found = $null
    foreach ($library in $libraries) {
        $manifest = Join-Path $library ("steamapps\appmanifest_{0}.acf" -f $app.Id)
        if (Test-Path -LiteralPath $manifest) {
            $text = Read-TextFile $manifest
            $installdir = Read-AcfField $text 'installdir'
            $full = ''
            if ($installdir) { $full = Join-Path $library ("steamapps\common\" + $installdir) }
            $found = [pscustomobject]@{
                Manifest = $manifest
                Name = Read-AcfField $text 'name'
                Build = Read-AcfField $text 'buildid'
                Updated = Format-Unix (Read-AcfField $text 'LastUpdated')
                Folder = $full
            }
            break
        }
    }
    if ($found) {
        if ($app.Id -eq '4191280') { $playtestInstalled = $true }
        Write-Output ''
        Write-Output ("{0} {1}: установлен" -f $app.Role, $app.Id)
        if ($found.Name) { Write-Output ("  имя: " + $found.Name) }
        Write-Output ("  buildid: " + $found.Build)
        if ($found.Updated) { Write-Output ("  манифест обновлён: " + $found.Updated) }
        if ($found.Folder) { Write-Output ("  папка: " + $found.Folder) }
        Write-Output '  Этот buildid передай в Start-Session.ps1 параметром -BuildId'
    } else {
        Write-Output ''
        Write-Output ("{0} {1}: в библиотеках Steam манифеста нет" -f $app.Role, $app.Id)
    }
}

Write-Output ''
if ($playtestInstalled) {
    Write-Output 'Дальше: чартер из README, затем Start-Session.ps1. Репаки и чужие сборки не ставить.'
    exit 0
}
Write-Output 'Плейтест 4191280 не установлен. Окно открытого теста главы 1 закрыли 9 ноября 2026. Пока билда нет, сессию не начинай: отчёт без игры будет пустым. Жди официальный билд в этом же приложении Steam или демо на странице 4151300.'
exit 3
