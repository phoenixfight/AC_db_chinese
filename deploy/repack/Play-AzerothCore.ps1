# Points the 3.3.5a client at a realmlist and starts the game.
# Adapted from Menu-AzerothCore.ps1 Do-Play: writes BOTH the root realmlist.wtf and every
# Data\<locale>\realmlist.wtf (the zhCN client reads its locale folder first).
#   .\Play-AzerothCore.ps1                       -> set realmlist to 127.0.0.1 and start Wow.exe
#   .\Play-AzerothCore.ps1 -CheckOnly           -> print what would change, change nothing
#   .\Play-AzerothCore.ps1 -RealmlistOnly       -> only write the realmlist files, do not start the game
#   .\Play-AzerothCore.ps1 -Realmlist 1.2.3.4 -Client D:\games\3.3.5
[CmdletBinding()]
param(
    [string]$Client,
    [string]$Realmlist = '127.0.0.1',
    [switch]$CheckOnly,
    [switch]$RealmlistOnly
)
$ErrorActionPreference = 'Stop'

if (-not $Client) {
    $saved = Join-Path $PSScriptRoot 'client.txt'
    if (Test-Path $saved) { $Client = (Get-Content $saved -TotalCount 1).Trim() }
}
if (-not $Client) { $Client = 'D:\games\3.3.5' }
if (-not (Test-Path (Join-Path $Client 'Wow.exe'))) { throw "Client not found: $Client\Wow.exe" }
if ($Realmlist -notmatch '^[A-Za-z0-9._-]+$') { throw "Invalid realmlist address: $Realmlist" }

$targets = @(Join-Path $Client 'realmlist.wtf')
$dataDir = Join-Path $Client 'Data'
if (Test-Path $dataDir) {
    foreach ($d in @(Get-ChildItem -LiteralPath $dataDir -Directory -ErrorAction SilentlyContinue)) {
        $f = Join-Path $d.FullName 'realmlist.wtf'
        if (Test-Path -LiteralPath $f) { $targets += $f }
    }
}
if ($targets.Count -eq 1) { $targets += (Join-Path $dataDir 'zhCN\realmlist.wtf') }

$line = 'SET realmlist "' + $Realmlist + '"'
foreach ($f in $targets) {
    Write-Output "  $f -> $line"
}
if ($CheckOnly) { Write-Output '  (CheckOnly: no files written, no game started)'; return }

foreach ($f in $targets) {
    $dir = Split-Path -Parent $f
    if (-not (Test-Path -LiteralPath $dir)) { New-Item -ItemType Directory -Force -LiteralPath $dir | Out-Null }
    Set-Content -LiteralPath $f $line -Encoding ascii
}
Write-Output "  realmlist set to $Realmlist in $($targets.Count) file(s)."
if ($RealmlistOnly) { return }
Start-Process (Join-Path $Client 'Wow.exe') -WorkingDirectory $Client
Write-Output '  3.3.5a client started.'
