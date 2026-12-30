# Starts MySQL, authserver and worldserver and keeps them running: if worldserver crashes it is started again after a short wait,
# until you shut the server down (menu 2 / Stop-AzerothCore.ps1) or close this window. A normal shutdown (exit code 0) ends the loop.
# Gives up when it crashes 5 times within 10 minutes. Adapted from wow-forever\repack\AutoRestart-WoWForever.ps1.
$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot -Parent
$flag = Join-Path $PSScriptRoot 'stop.flag'
$log = Join-Path $PSScriptRoot 'autorestart.log'
$server = Join-Path $root 'server'
. "$PSScriptRoot\mysql-helpers.ps1"
. "$PSScriptRoot\ConfigCheck.ps1"
function Log($m) { $l = "$(Get-Date -Format 's')  $m"; Write-Host $l; Add-Content -LiteralPath $log $l }
if (Test-Path -LiteralPath $flag) { Remove-Item -LiteralPath $flag -ErrorAction SilentlyContinue }
$crashes = New-Object System.Collections.Generic.List[datetime]
Log 'Auto-restart started. Menu option 2 (Shut down server) stops it.'
while (-not (Test-Path $flag)) {
    if (-not (Test-MySqlPort (Get-OurMySqlPort $root))) {
        Log 'Starting MySQL...'
        try { Start-OurMySql $root | Out-Null; Sync-AcoreUser $root; Sync-AcoreConfDbPassword $root | ForEach-Object { Log $_ } }
        catch { Log "$_"; Start-Sleep 30; continue }
    }
    $w = Get-Process worldserver -ErrorAction SilentlyContinue | Select-Object -First 1
    if (-not $w) {
        Log 'Starting worldserver...'
        try { Test-GamePorts $root } catch { Log "Not starting: $_"; break }
        $cfg = Test-ServerConfig (Join-Path $server 'configs') -Names @('worldserver', 'authserver')
        $cfg.Lines | ForEach-Object { Log $_ }
        if (-not $cfg.Ok) { Log 'Not starting: a settings file has a problem. Fix it and start again.'; break }
        $w = Start-Process (Join-Path $server 'worldserver.exe') -WorkingDirectory $server -WindowStyle Minimized -PassThru
        $null = $w.Handle
        $since = (Get-Date).AddMinutes(-1)
    }
    if (-not $w.HasExited -and -not (Get-Process authserver -ErrorAction SilentlyContinue) -and -not (Test-Path $flag)) {
        Log 'Starting authserver (the login server)...'
        Start-Process (Join-Path $server 'authserver.exe') -WorkingDirectory $server -WindowStyle Minimized
    }
    while (-not $w.HasExited -and -not (Test-Path $flag)) { Start-Sleep 5 }
    if (Test-Path $flag) { break }
    $w.WaitForExit()
    $code = $w.ExitCode
    if ($null -eq $code -or "$code" -eq '') {
        $tail = if (Test-Path (Join-Path $server 'logs\Server.log')) { Get-Content (Join-Path $server 'logs\Server.log') -Tail 5 -ErrorAction SilentlyContinue } else { @() }
        if (@($tail) -match 'Halting process') { $code = 0 }
    }
    if ($code -eq 0) { Log 'worldserver shut down normally. Auto-restart ends.'; break }
    Log ("worldserver stopped unexpectedly (exit code {0})." -f $code)
    $tail40 = if (Test-Path (Join-Path $server 'logs\Server.log')) { Get-Content (Join-Path $server 'logs\Server.log') -Tail 40 -ErrorAction SilentlyContinue } else { @() }
    $confLines = @($tail40 | Where-Object { $_ -match '(?i)(\.conf\b|config(uration)? file|invalid value|Cannot connect to|Unknown database|Access denied for user|could not (load|open))' })
    if ($confLines.Count -gt 0 -and $since -and -not ((Select-String -Path (Join-Path $server 'logs\Server.log') -Pattern 'World Initialized In' -Quiet -ErrorAction SilentlyContinue))) {
        Log 'worldserver stopped on a settings or database problem, not a crash. The server says:'
        $confLines | Select-Object -Last 5 | ForEach-Object { Log ("   " + $_.Trim()) }
        break
    }
    $now = Get-Date; $crashes.Add($now)
    $recent = @($crashes | Where-Object { ($now - $_).TotalMinutes -le 10 })
    if ($recent.Count -ge 5) { Log 'Crashed 5 times within 10 minutes: not restarting again.'; break }
    Log 'Restarting in 15 seconds...'
    Start-Sleep 15
}
if (Test-Path -LiteralPath $flag) { Remove-Item -LiteralPath $flag -ErrorAction SilentlyContinue }
Log 'Auto-restart ended.'
