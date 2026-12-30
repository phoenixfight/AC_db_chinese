# Puts back a backup made by Backup-Now.ps1 (acore_auth, acore_characters, acore_world).
# Adapted from wow-forever\repack\restore-backup.ps1. Overwrites your current accounts and characters with the backed-up ones.
#   .\restore-backup.ps1                       -> lists the backups
#   .\restore-backup.ps1 -Backup pre-0.2.0-20261012-135222
param([string]$Backup, [switch]$Yes)
$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot -Parent
$all = @(Get-ChildItem "$root\backups" -Directory -Filter 'pre-*' -ErrorAction SilentlyContinue | Sort-Object CreationTime -Descending)
if (-not $Backup) {
    if (-not $all) { 'No backups found.'; return }
    'Backups (newest first):'; $all | ForEach-Object { "  $($_.Name)" }
    'Run: .\restore-backup.ps1 -Backup <name>'; return
}
$dir = Join-Path "$root\backups" $Backup
if (-not (Test-Path $dir)) { throw "No such backup: $dir" }
if (-not $Yes) {
    $a = Read-Host "This replaces your current characters and accounts with the state of $Backup. Type YES to continue"
    if ($a -ne 'YES') { 'Cancelled.'; return }
}
& "$PSScriptRoot\Stop-AzerothCore.ps1" | Out-Null
$mysqlBin = "$root\mysql\bin"; $ini = "$root\config\my.ini"
. "$PSScriptRoot\mysql-helpers.ps1"
Start-OurMySql $root
foreach ($db in 'acore_auth', 'acore_characters', 'acore_world') {
    $gz = "$dir\$db.sql.gz"
    if (-not (Test-Path $gz)) { continue }
    "Restoring $db..."
    $tmp = "$env:TEMP\acore-restore-$db.sql"
    $in = [IO.File]::OpenRead($gz); $z = New-Object IO.Compression.GZipStream($in, [IO.Compression.CompressionMode]::Decompress)
    $out = [IO.File]::Create($tmp); $z.CopyTo($out); $out.Dispose(); $z.Dispose(); $in.Dispose()
    & "$mysqlBin\mysql.exe" "--defaults-file=$ini" -u root -e "DROP DATABASE IF EXISTS ``$db``; CREATE DATABASE ``$db`` DEFAULT CHARSET utf8mb4 COLLATE utf8mb4_unicode_ci;"
    cmd /c "`"$mysqlBin\mysql.exe`" --defaults-file=`"$ini`" --default-character-set=utf8mb4 -u root $db < `"$tmp`""
    if ($LASTEXITCODE) { throw "Restoring $db failed (the backup file is still in $dir)." }
    Remove-Item -LiteralPath $tmp
}
"Restored. Start the server with repack\Start-AzerothCore.ps1."
