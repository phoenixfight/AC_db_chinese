# Checks whether the consolidated zhCN localization patch needs (re)applying, and applies it if so.
#
# Decision rules:
#   - Patch SHA256 not recorded in acore_world.zhcn_patch_log  -> apply (new/updated patch).
#   - Any fingerprint count below manifest.expected            -> apply (data lost/overwritten).
#   - Otherwise                                               -> nothing to do (idempotent).
#   - -Force always applies; -CheckOnly only reports.
#
# Called automatically by Start-AzerothCore.ps1 after MySQL is up.
param(
    [switch]$CheckOnly,
    [switch]$Force
)

$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $PSScriptRoot
. (Join-Path $PSScriptRoot 'mysql-helpers.ps1')

$mysql = Join-Path $Root 'mysql\bin\mysql.exe'
$arg = "--defaults-file=$Root\config\my.ini"
$patch = Join-Path $PSScriptRoot 'zhcn-patch.sql'
$manifestPath = Join-Path $PSScriptRoot 'zhcn-patch.manifest.json'
if (-not (Test-Path $patch) -or -not (Test-Path $manifestPath)) {
    throw "zhCN patch or manifest missing: $patch"
}
$manifest = Get-Content $manifestPath -Raw -Encoding UTF8 | ConvertFrom-Json

$port = Get-OurMySqlPort $Root
if (-not (Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue)) {
    Start-OurMySql $Root
    for ($i = 0; $i -lt 30; $i++) {
        if (Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue) { break }
        Start-Sleep 1
    }
}

function Invoke-Query([string]$sql, [string]$db = '') {
    $eap = $ErrorActionPreference; $ErrorActionPreference = 'Continue'
    try {
        $out = @(& $mysql $arg -u root --default-character-set=utf8mb4 -N -B -e $sql $db 2>&1 |
                 ForEach-Object { "$_" } | Where-Object { $_ -notmatch 'Using a password on the command line' })
    } finally { $ErrorActionPreference = $eap }
    if ($LASTEXITCODE) { throw "MySQL query failed: $($out -join ' ')" }
    return ,$out
}

Invoke-Query "CREATE TABLE IF NOT EXISTS acore_world.zhcn_patch_log (patch_sha256 CHAR(64) NOT NULL PRIMARY KEY, applied_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='Consolidated zhCN patch application log';"

$sha = (Get-FileHash -LiteralPath $patch -Algorithm SHA256).Hash.ToLower()
$applied = (Invoke-Query "SELECT COUNT(*) FROM acore_world.zhcn_patch_log WHERE patch_sha256='$sha'")[0]
$drift = @()
foreach ($check in $manifest.checks) {
    $actual = [int](Invoke-Query $check.sql)[0]
    if ($actual -lt [int]$check.expected) {
        $drift += "  - $($check.label): $actual < $($check.expected)"
    }
}

$need = [bool]($Force -or ($applied -eq 0) -or ($drift.Count -gt 0))
Write-Output "zhCN patch: sha256=$($sha.Substring(0,12))... recorded=$($applied -ne 0) fingerprints=$($manifest.checks.Count) drift=$($drift.Count)"
if ($drift.Count) { Write-Output 'Data drift detected:'; $drift | ForEach-Object { Write-Output $_ } }
if (-not $need) { Write-Output 'zhCN patch: already up to date, nothing to import.'; return }
if ($CheckOnly) { Write-Output 'zhCN patch: import/update required (-CheckOnly, no changes made).'; return }

$posix = $patch.Replace('\', '/')
Write-Output 'zhCN patch: applying...'
$eap = $ErrorActionPreference; $ErrorActionPreference = 'Continue'
try {
    $out = @(& $mysql $arg -u root --default-character-set=utf8mb4 acore_world -e "source $posix" 2>&1 |
             ForEach-Object { "$_" } | Where-Object { $_ -notmatch 'Using a password on the command line' })
} finally { $ErrorActionPreference = $eap }
if ($LASTEXITCODE) { throw "zhCN patch application failed: $(($out | Select-Object -Last 10) -join ' ')" }
Invoke-Query "INSERT INTO acore_world.zhcn_patch_log (patch_sha256, applied_at) VALUES ('$sha', NOW()) ON DUPLICATE KEY UPDATE applied_at=NOW();"
$fail = 0
foreach ($check in $manifest.checks) {
    if ([int](Invoke-Query $check.sql)[0] -lt [int]$check.expected) { $fail++ }
}
Write-Output "zhCN patch: applied and logged (post-check failures: $fail)."
if ($fail) { throw "zhCN patch post-check failed for $fail fingerprint(s)." }
