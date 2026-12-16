$ErrorActionPreference = 'Stop'
$fixture = Join-Path ([IO.Path]::GetTempPath()) ('workspace-retention-test-' + [guid]::NewGuid().ToString('N'))
$workspace = Join-Path $fixture '_workspace'
$archives = Join-Path $fixture 'archives'
New-Item -ItemType Directory -Path (Join-Path $workspace 'db-backups') -Force | Out-Null
New-Item -ItemType Directory -Path (Join-Path $workspace 'backups') -Force | Out-Null
New-Item -ItemType Directory -Path (Join-Path $workspace 'graphify-care7') -Force | Out-Null
Set-Content (Join-Path $workspace 'graphify-care7/keep.txt') 'tool data'
for ($i = 1; $i -le 5; $i++) {
    $dir = Join-Path $workspace "deploy-test-2026120$i"
    New-Item -ItemType Directory -Path $dir | Out-Null
    Set-Content (Join-Path $dir 'source.txt') "source $i"
    $dump = Join-Path $workspace "db-backups/test-$i.dump"
    Set-Content $dump "dump $i"
    (Get-Item $dump).LastWriteTimeUtc = [datetime]::new(2026, 12, $i)
}
$old = Join-Path $workspace 'backups/old.dump'
Set-Content $old 'old manual backup'
(Get-Item $old).LastWriteTimeUtc = [datetime]::new(2026, 1, 1)
$script = Join-Path $PSScriptRoot 'workspace-retention.ps1'
$plan = (& $script -WorkspaceRoot $workspace -ArchiveRoot $archives | Out-String | ConvertFrom-Json)
if ($plan.archiveFiles -ne 5 -or !(Test-Path $old)) { throw 'Dry run modified source or selected incorrect files.' }
$result = (& $script -WorkspaceRoot $workspace -ArchiveRoot $archives -Apply | Out-String | ConvertFrom-Json)
if ($result.removedFiles -ne 5) { throw 'Incorrect removal count.' }
if (@(Get-ChildItem $workspace -Directory -Filter 'deploy-*').Count -ne 3) { throw 'Latest deployments not retained.' }
if (@(Get-ChildItem (Join-Path $workspace 'db-backups') -File).Count -ne 3) { throw 'Latest DB backups not retained.' }
if (!(Test-Path (Join-Path $workspace 'graphify-care7/keep.txt'))) { throw 'Tool data modified.' }
$zip = [IO.Compression.ZipFile]::OpenRead($result.archive)
try { if ($zip.Entries.Count -ne 5) { throw 'Archive incomplete.' } } finally { $zip.Dispose() }
$again = (& $script -WorkspaceRoot $workspace -ArchiveRoot $archives -Apply | Out-String | ConvertFrom-Json)
if ($again.archiveFiles -ne 0) { throw 'Retention is not idempotent.' }
Write-Output "PASS: dry run, latest-three retention, manual backups, complete archive, protected tools, repeat run. Fixture: $fixture"
