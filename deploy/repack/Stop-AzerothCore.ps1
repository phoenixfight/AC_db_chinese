# Stops worldserver (saves every character first), then authserver, then MySQL. Also ends a running auto-restart.
# Adapted from D:\games\wow-forever\repack\Stop-WoWForever.ps1.
New-Item -ItemType File -Force (Join-Path $PSScriptRoot 'stop.flag') | Out-Null
try { . "$PSScriptRoot\console-send.ps1" } catch { Write-Warning "console-send.ps1: $($_.Exception.Message)" }
if (Get-Process worldserver -ErrorAction SilentlyContinue) { 'Saving characters and stopping worldserver...' }
$how = 'not running'
if (Get-Command Stop-WorldserverSaved -ErrorAction SilentlyContinue) { $how = Stop-WorldserverSaved 600 }
elseif ($w = Get-Process worldserver -ErrorAction SilentlyContinue | Select-Object -First 1) {
    $null = $w.CloseMainWindow()
    $how = if ($w.WaitForExit(60000)) { 'stopped' } else { 'timeout' }
}
switch ($how) {
    'not running' { 'worldserver not running' }
    'stopped'     { 'worldserver saved and stopped' }
    default       {
        $w = Get-Process worldserver -ErrorAction SilentlyContinue
        if ($w) { $w | Stop-Process -Force }
        'worldserver did not stop in time and was force-stopped; the last minutes of play may be lost'
    }
}
$p = Get-Process authserver -ErrorAction SilentlyContinue
if (-not $p) { 'authserver not running' }
else {
    $null = $p.CloseMainWindow()
    if ($p.WaitForExit(60000)) { 'authserver stopped' } else { Stop-Process -Id $p.Id -Force; 'authserver force-stopped' }
}
$root = Split-Path $PSScriptRoot -Parent
$admin = Join-Path $root 'mysql\bin\mysqladmin.exe'
function Get-OurMysqld { Get-Process mysqld -ErrorAction SilentlyContinue | Where-Object { -not $_.Path -or $_.Path -like "$root\*" } }
if (Get-OurMysqld) {
    try {
        $psi = New-Object System.Diagnostics.ProcessStartInfo $admin
        $psi.Arguments = "`"--defaults-file=$root\config\my.ini`" -u root shutdown"
        $psi.UseShellExecute = $false; $psi.CreateNoWindow = $true
        $psi.RedirectStandardInput = $true; $psi.RedirectStandardOutput = $true; $psi.RedirectStandardError = $true
        $m = [System.Diagnostics.Process]::Start($psi)
        $m.StandardInput.Close()
        $null = $m.StandardOutput.ReadToEndAsync(); $null = $m.StandardError.ReadToEndAsync()
        if (-not $m.WaitForExit(120000)) { try { $m.Kill() } catch { } }
    } catch { Write-Warning "mysqladmin: $($_.Exception.Message)" }
    $d = Get-OurMysqld
    if ($d) { $null = $d | Wait-Process -Timeout 120 -ErrorAction SilentlyContinue }
    if (Get-OurMysqld) { Write-Warning 'MySQL is still running; close it with the Stop button again or restart Windows.' }
    else { 'MySQL stopped' }
} else { 'MySQL not running' }
'Stopped.'
