# AzerothCore control panel. One window that stays open: start/stop/restart, auto-restart, accounts, settings, backups, play.
# Adapted from D:\games\wow-forever\repack\Menu.ps1. Windows PowerShell 5.1.
param([string]$Run)
$ErrorActionPreference = 'Continue'
$root = Split-Path $PSScriptRoot -Parent
$here = $PSScriptRoot
$Host.UI.RawUI.WindowTitle = 'AzerothCore Control'
try { $Host.UI.RawUI.WindowSize = New-Object System.Management.Automation.Host.Size(100, 34) } catch { }

$banner = @'
    _   ____ ___ ____ _   _    _    ____ ___ ____   _____ ____  _   _  ___
   / \ / ___|_ _|  _ \| | | |  / \  |  _ \_ _|  _ \ | ____|  _ \| \ | |/ _ \
  / _ \ |    | || |_) | | | | / _ \ | |_) | || |_) ||  _| | |_) |  \| | | | |
 / ___ \ |___| ||  __/| |_| |/ ___ \|  _ <| ||  __/ | |___|  _ <| |\  | |_| |
/_/   \_\____|___|_|   \___/_/   \_\_| \_\___|_|    |_____|_| \_\|_| \_|\___/
'@

function ServerUp { [bool](Get-Process worldserver -ErrorAction SilentlyContinue) }
function RestarterProc {
    Get-CimInstance Win32_Process -Filter "Name='powershell.exe'" -ErrorAction SilentlyContinue | Where-Object { $_.CommandLine -like '*AutoRestart-AzerothCore.ps1*' }
}
function PlayersOnline {
    $m = Join-Path $root 'mysql\bin\mysql.exe'
    if (-not (Test-Path $m)) { return $null }
    try {
        $n = & $m "--defaults-file=$root\config\my.ini" -u root -N -s -e 'SELECT COUNT(*) FROM acore_characters.characters WHERE online=1' 2>$null
        if ($LASTEXITCODE -eq 0 -and $n -match '^\d+$') { return [int]$n }
    } catch { }
    $null
}
function Pause-Menu { Write-Host ''; Write-Host '  Press any key to go back to the menu...' -ForegroundColor DarkGray; $null = [Console]::ReadKey($true) }
function Ask([string]$q) { Write-Host "  $q " -NoNewline -ForegroundColor Yellow; $k = [Console]::ReadKey($true); Write-Host $k.KeyChar; $k.KeyChar.ToString().ToUpper() }
function Opt([string]$key, [string]$text, [string]$color = 'White') {
    Write-Host ('    {0} - ' -f $key) -NoNewline -ForegroundColor Gray
    Write-Host $text -ForegroundColor $color
}
function Script-Run([string]$name, [string[]]$more = @()) { & (Join-Path $here $name) @more }

function Draw {
    Clear-Host
    Write-Host ''
    Write-Host $banner -ForegroundColor Yellow
    $up = ServerUp
    Write-Host '  Server:  ' -NoNewline -ForegroundColor Cyan
    if ($up) {
        Write-Host 'RUNNING' -NoNewline -ForegroundColor Green
        $p = PlayersOnline
        if ($null -ne $p) { Write-Host ("    players online: {0}" -f $p) -NoNewline -ForegroundColor Cyan }
    } else { Write-Host 'STOPPED' -NoNewline -ForegroundColor Red }
    $r = RestarterProc
    Write-Host '    Game data: ' -NoNewline -ForegroundColor Cyan
    if (Test-Path (Join-Path $root 'server\data\dbc')) { Write-Host 'present' -NoNewline -ForegroundColor Green } else { Write-Host 'MISSING' -NoNewline -ForegroundColor Red }
    Write-Host '    Restarter: ' -NoNewline -ForegroundColor Cyan
    if ($r) { Write-Host 'ON' -ForegroundColor Green } else { Write-Host 'off' -ForegroundColor DarkGray }
    Write-Host ''
    Opt '1' 'Start server' $(if ($up) { 'DarkGray' } else { 'Green' })
    Opt '2' 'Stop server' $(if ($up) { 'Red' } else { 'DarkGray' })
    Opt '3' 'Restart server'
    Opt 'T' 'Restarter mode (restarts the server by itself if it crashes)'
    Write-Host ''
    Opt 'P' 'Play (sets realmlist to 127.0.0.1 and starts the 3.3.5a client)'
    Opt 'A' 'Create account'
    Opt 'S' 'Server settings (opens server\configs\worldserver.conf)'
    Opt 'B' 'Backup now / restore a backup'
    Opt 'K' 'Check config'
    Write-Host ''
    Opt 'H' 'Help'
    Opt '0' 'Exit (the server keeps running)'
    Write-Host ''
}

function Do-Start {
    if (ServerUp) { Write-Host '  The server is already running.' -ForegroundColor Yellow; return }
    Write-Host '  Starting. The first start can take several minutes while the database is prepared...' -ForegroundColor Cyan
    try { Script-Run 'Start-AzerothCore.ps1' } catch { Write-Host "  $($_.Exception.Message)" -ForegroundColor Red }
}
function Do-Stop {
    if (-not (ServerUp) -and -not (Get-Process authserver, mysqld -ErrorAction SilentlyContinue)) { Write-Host '  The server is not running.' -ForegroundColor Yellow; return }
    Write-Host '  Saving characters and stopping...' -ForegroundColor Cyan
    Script-Run 'Stop-AzerothCore.ps1'
}
function Do-Restart {
    $wasOn = [bool](RestarterProc)
    Do-Stop
    Start-Sleep 3
    Do-Start
    if ($wasOn) { Do-Restarter-On }
}
function Do-Restarter-On {
    Start-Process powershell.exe -ArgumentList '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', "`"$here\AutoRestart-AzerothCore.ps1`"" -WindowStyle Minimized
    Write-Host '  Restarter mode is ON (a minimized window watches the server).' -ForegroundColor Green
}
function Do-Restarter {
    $r = @(RestarterProc)
    if ($r.Count) {
        $r | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
        Write-Host '  Restarter mode is OFF.' -ForegroundColor Yellow
    } else { Do-Restarter-On }
}
function Do-Settings {
    $f = Join-Path $root 'server\configs\worldserver.conf'
    Start-Process notepad.exe -ArgumentList "`"$f`""
    Write-Host '  Opened server\configs\worldserver.conf in Notepad. Save, then restart the server (3) for changes to apply.' -ForegroundColor Cyan
}
function Do-Backup {
    $k = Ask 'B - [1] backup now   [2] restore a backup   [other] back:'
    if ($k -eq '1') {
        try { Script-Run 'Backup-Now.ps1' } catch { Write-Host "  $($_.Exception.Message)" -ForegroundColor Red }
    } elseif ($k -eq '2') {
        $all = @(Get-ChildItem (Join-Path $root 'backups') -Directory -Filter 'pre-*' -ErrorAction SilentlyContinue | Sort-Object CreationTime -Descending)
        if (-not $all) { Write-Host '  No backups yet. Use "1" first.' -ForegroundColor Yellow; return }
        for ($n = 0; $n -lt $all.Count -and $n -lt 9; $n++) { Write-Host ("    {0} - {1}" -f ($n + 1), $all[$n].Name) }
        $c = Ask 'Which one? (number, other = cancel):'
        if ($c -match '^[1-9]$' -and [int]$c -le $all.Count) { & (Join-Path $here 'restore-backup.ps1') -Backup $all[[int]$c - 1].Name }
    }
}
function Do-Play {
    try { Script-Run 'Play-AzerothCore.ps1' }
    catch { Write-Host "  $($_.Exception.Message)" -ForegroundColor Yellow }
}
function Do-Help {
    Write-Host @'

  Start / Stop / Restart  Run the server. Restart saves everything first. Stop saves characters and shuts down MySQL too.
  Restarter mode (T)      A small minimized window watches the server and starts it again if it crashes. Gives up after 5 crashes in 10 minutes.
  Create account          Name, password, optional GM. The server must be running.
  Server settings         Opens server\configs\worldserver.conf (keep a copy of your changes before updating).
  Backup / restore        Backs up acore_auth, acore_characters and acore_world.
  Play (P)                Points the local 3.3.5a client at 127.0.0.1 and starts it.
  Logs                    server\logs\Server.log and server\logs\Errors.log.
  Closing this window     The server keeps running. Use 2 to stop it.
'@ -ForegroundColor Gray
}

function Dispatch([string]$k) {
    switch ($k) {
        '1' { Do-Start } '2' { Do-Stop } '3' { Do-Restart } 'T' { Do-Restarter } 'P' { Do-Play }
        'A' { try { Script-Run 'Create-Account.ps1' } catch { Write-Host "  $($_.Exception.Message)" -ForegroundColor Red } }
        'S' { Do-Settings } 'B' { Do-Backup } 'K' { Script-Run 'Check-Config.ps1' -NoPause } 'H' { Do-Help }
        default { return $false }
    }
    $true
}

if ($Run) { $null = Dispatch $Run.ToUpper(); Pause-Menu }
while ($true) {
    Draw
    $k = Ask 'Enter your choice:'
    if ($k -eq '0') {
        if (ServerUp) { if ((Ask 'The server keeps running. Exit this menu? (Y/N)') -ne 'Y') { continue } }
        break
    }
    if (Dispatch $k) { Pause-Menu }
}
