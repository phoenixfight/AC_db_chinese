# Creates a game account through the running worldserver console ("account create"), nothing is written to the database directly.
# Adapted from D:\games\wow-forever\repack\Create-Account.ps1 for AzerothCore.
#   .\Create-Account.ps1                          -> asks everything
#   .\Create-Account.ps1 -Name x -GM              -> asks only for the password
#   .\Create-Account.ps1 -Name x -Password p -GM  -> non-interactive (for scripts)
[CmdletBinding()]
param([string]$Name, [string]$Password, [switch]$GM, [switch]$NoGmQuestion)
$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot -Parent
. "$PSScriptRoot\console-send.ps1"

function Test-AccountName($n) { $n -match '^[A-Za-z0-9._@+-]{3,60}$' }
function Test-Password($p) { $p.Length -ge 6 -and $p.Length -le 16 -and $p -match '^[\x21-\x7E]+$' -and $p -notmatch '[''"`;]' }
function Invoke-Query($sql) {
    $mysql = Join-Path $root 'mysql\bin\mysql.exe'
    if (-not (Test-Path $mysql)) { throw "mysql\bin\mysql.exe is missing." }
    $eap = $ErrorActionPreference; $ErrorActionPreference = 'Continue'
    try { $out = @(& $mysql "--defaults-file=$root\config\my.ini" -u root -N -B -e $sql 2>&1 | ForEach-Object { "$_" }); $code = $LASTEXITCODE }
    finally { $ErrorActionPreference = $eap }
    $rows = @($out | Where-Object { $_ -notmatch '^mysql(\.exe)?: \[Warning\]' })
    if ($code) { throw "The database could not be read (MySQL exit code $code): $(($rows -join ' ').Trim())" }
    ($rows -join "`n").Trim()
}
function Read-Plain($prompt) {
    $s = Read-Host $prompt -AsSecureString
    $b = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($s)
    try { [Runtime.InteropServices.Marshal]::PtrToStringBSTR($b) } finally { [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($b) }
}

for ($i = 0; $i -lt 60 -and -not (Get-Process worldserver -ErrorAction SilentlyContinue); $i++) {
    if ($i -eq 0) { Write-Host 'Waiting for the server window to start...' }
    Start-Sleep -Seconds 1
}
if (-not (Get-Process worldserver -ErrorAction SilentlyContinue)) {
    Write-Host 'The server is not running. Start it first (menu 1 or 3), then create the account.' -ForegroundColor Yellow
    return
}
$log = Join-Path $root 'server\logs\Server.log'
if (-not ((Test-Path $log) -and (Select-String -Path $log -Pattern 'World Initialized In' -Quiet))) {
    Write-Host 'Waiting for the server to finish starting...'
    $deadline = (Get-Date).AddMinutes(30)
    do { Start-Sleep 5 } until (((Test-Path $log) -and (Select-String -Path $log -Pattern 'World Initialized In' -Quiet)) -or -not (Get-Process worldserver -ErrorAction SilentlyContinue) -or (Get-Date) -gt $deadline)
    if (-not (Get-Process worldserver -ErrorAction SilentlyContinue)) { throw 'The server stopped while starting. See server\logs\Server.log.' }
}

while (-not $Name -or -not (Test-AccountName $Name)) {
    if ($Name) { Write-Host 'Use 3 to 60 letters, digits or . _ - + @ (no spaces).' -ForegroundColor Yellow }
    $Name = (Read-Host 'Account name (this is what you type to log in)').Trim()
}
$taken = Invoke-Query "SELECT COUNT(*) FROM acore_auth.account WHERE UPPER(username)=UPPER('$Name')"
if ($taken -notmatch '^\d+$') { throw "The database gave no answer to the account check (got '$taken'). Is MySQL running?" }
if ($taken -ne '0') { Write-Host "An account called $Name already exists. Use another name." -ForegroundColor Yellow; return }

if ($Password) {
    if (-not (Test-Password $Password)) { throw 'Use 6 to 16 characters, no spaces and none of  " '' ` ;' }
    $pw = $Password
} else {
    while ($true) {
        $pw = Read-Plain 'Password (6 to 16 characters, no spaces)'
        if (-not (Test-Password $pw)) { Write-Host 'Use 6 to 16 characters, no spaces and none of  " '' ` ;' -ForegroundColor Yellow; continue }
        if ($pw -ne (Read-Plain 'Password again')) { Write-Host 'The two passwords differ. Try again.' -ForegroundColor Yellow; continue }
        break
    }
}
if (-not $GM -and -not $NoGmQuestion) {
    $a = Read-Host 'Make this a GM (admin) account? [y/N]'
    $GM = ($a -match '^(y|yes|j|ja)$')
}

for ($try = 1; $try -le 3; $try++) {
    Send-WorldserverCommand "account create $Name $pw"
    for ($i = 0; $i -lt 12; $i++) {
        Start-Sleep 1
        $r = Invoke-Query "SELECT COUNT(*) FROM acore_auth.account WHERE UPPER(username)=UPPER('$Name')"
        if ($r -eq '1') { break }
    }
    if ($r -eq '1') { break }
}
if ($r -ne '1') {
    Write-Host "`nThe server did not confirm the account. Open the worldserver window (taskbar) and type:" -ForegroundColor Yellow
    Write-Host "   account create $Name <your password>"
    return
}
if ($GM) {
    Send-WorldserverCommand "account set gmlevel $Name 3 -1"
    $lvl = ''
    for ($i = 0; $i -lt 10; $i++) {
        Start-Sleep 1
        $lvl = Invoke-Query "SELECT MAX(gmlevel) FROM acore_auth.account_access WHERE id=(SELECT id FROM acore_auth.account WHERE UPPER(username)=UPPER('$Name'))"
        if ($lvl -eq '3') { break }
    }
    if ($lvl -ne '3') { Write-Host "The account exists but the GM level was not confirmed. In the worldserver window type:  account set gmlevel $Name 3 -1" -ForegroundColor Yellow }
}
Write-Host "`nDone. Account created: $Name" -ForegroundColor Green
Write-Host 'Start the game with Play (P) in the control panel, log in, realm name is as set in acore_auth.realmlist.'
