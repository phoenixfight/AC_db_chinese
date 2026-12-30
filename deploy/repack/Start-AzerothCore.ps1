# Starts MySQL, authserver and worldserver from the AzerothCore folder and waits until the world is up.
# Adapted from D:\games\wow-forever\repack\Start-WoWForever.ps1.
# Layout: <root>\{server\, mysql\, mysql-data\, config\my.ini, repack\ (this script), secrets\mysql.txt}
param([switch]$SkipZhCNPatch)
$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot -Parent
$dir = Join-Path $root 'server'
$configDir = Join-Path $dir 'configs'
$logDir = Join-Path $dir 'logs'
New-Item -ItemType Directory -Force $logDir | Out-Null
$stopFlag = Join-Path $PSScriptRoot 'stop.flag'
if (Test-Path -LiteralPath $stopFlag) { Remove-Item -LiteralPath $stopFlag -ErrorAction SilentlyContinue }
. "$PSScriptRoot\mysql-helpers.ps1"
. "$PSScriptRoot\ConfigCheck.ps1"

Start-OurMySql $root
Sync-AcoreUser $root
Sync-AcoreConfDbPassword $root
if (-not $SkipZhCNPatch -and (Test-Path "$PSScriptRoot\zhcn-patch.sql")) {
    & "$PSScriptRoot\Apply-ZhCNPatch.ps1"
}
Test-GamePorts $root

$cfg = Test-ServerConfig $configDir -Names @('worldserver', 'authserver')
$cfg.Lines
if (-not $cfg.Ok) { throw 'A settings file has a problem the server stops on (see PROBLEM above: file and line number). Fix that line and start again.' }

function Test-WorldInitialized([string]$LogDir, [datetime]$Since) {
    $log = Join-Path $LogDir 'Server.log'
    if (-not (Test-Path $log)) { return $false }
    if ((Get-Item $log).LastWriteTime -lt $Since.AddSeconds(-5)) { return $false }
    Select-String -Path $log -Pattern 'World Initialized In' -Quiet -ErrorAction SilentlyContinue
}

foreach ($exe in 'authserver', 'worldserver') {
    if (Get-Process $exe -ErrorAction SilentlyContinue) { "$exe already running"; continue }
    $since = Get-Date
    Start-Process (Join-Path $dir "$exe.exe") -WorkingDirectory $dir -WindowStyle Minimized
    "$exe started"
    if ($exe -eq 'worldserver') {
        # The first start applies the automatic database updater SQL and can take several minutes.
        'The worldserver window stays quiet while it loads; progress is in server\logs\Server.log. The first start can take several minutes.'
        $deadline = (Get-Date).AddMinutes(30)
        do { Start-Sleep 5 } until ((Test-WorldInitialized $logDir $since) -or
                                    -not (Get-Process worldserver -ErrorAction SilentlyContinue) -or (Get-Date) -gt $deadline)
        if (-not (Get-Process worldserver -ErrorAction SilentlyContinue)) {
            $logs = @((Join-Path $logDir 'Server.log'), (Join-Path $logDir 'Errors.log')) | Where-Object { Test-Path $_ }
            $why = if ($logs.Count) { Select-String -Path $logs -Pattern 'Could not connect to MySQL|Access denied|Unknown database|duplicate key name|Failed open file' -ErrorAction SilentlyContinue | Select-Object -Last 1 } else { $null }
            if ($why) { "Server error: $($why.Line.Trim())" }
            $dbWhy = Test-WorldDbLogin $root
            if ($dbWhy) { "MySQL said: $dbWhy" }
            throw 'worldserver exited during startup. See server\logs\Server.log and server\logs\Errors.log.'
        }
        if (-not (Test-WorldInitialized $logDir $since)) { Write-Warning 'No "World Initialized In" line after 30 minutes. Check server\logs\Server.log.' }
        else { 'World initialized.' }
    }
}
'Server is up. Set realmlist.wtf to 127.0.0.1 and start D:\games\3.3.5\Wow.exe to play.'
