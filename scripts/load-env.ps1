# Dot-source from a terminal: . ./scripts/load-env.ps1
# Parse plain KEY=value entries without executing the file as PowerShell code.
param([string]$EnvFile = (Join-Path $PSScriptRoot '..\marketminds.env'))
$ErrorActionPreference = 'Stop'
if (-not (Test-Path -LiteralPath $EnvFile)) {
    throw 'Copy .env.example to marketminds.env and configure it first.'
}
foreach ($line in Get-Content -LiteralPath $EnvFile) {
    if ($line -match '^\s*(?:#|$)') { continue }
    if ($line -notmatch '^\s*([A-Za-z_][A-Za-z0-9_]*)=(.*)$') {
        throw 'Invalid environment entry. Use KEY=value, one per line.'
    }
    $entryName = $Matches[1]
    $entryValue = $Matches[2].Trim()
    if ($entryValue.Length -ge 2 -and (
        ($entryValue.StartsWith('"') -and $entryValue.EndsWith('"')) -or
        ($entryValue.StartsWith("'") -and $entryValue.EndsWith("'")))) {
        $entryValue = $entryValue.Substring(1, $entryValue.Length - 2)
    }
    [Environment]::SetEnvironmentVariable($entryName, $entryValue, 'Process')
}
