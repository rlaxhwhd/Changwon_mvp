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

# Compact helpers only after a verified archive; preserve evidence and frozen source.
$latest = Join-Path $workspace 'deploy-test-20261205'
Set-Content (Join-Path $latest 'build.py') 'legacy build'
Set-Content (Join-Path $latest 'remote.py') 'legacy remote'
Set-Content (Join-Path $latest 'results.json') '{"verified":true}'
New-Item -ItemType Directory -Path (Join-Path $latest 'source') | Out-Null
Set-Content (Join-Path $latest 'source/app.py') 'frozen source'
$compact = (& $script -WorkspaceRoot $workspace -ArchiveRoot $archives -CompactDeployTools | Out-String | ConvertFrom-Json)
if ($compact.archiveFiles -ne 2 -or !(Test-Path (Join-Path $latest 'build.py'))) { throw 'Compact dry run incorrect.' }
# An unavailable destination must never remove a helper.
$blocked = Join-Path $fixture 'not-a-directory'
Set-Content $blocked 'occupied'
$failed = $false
try { & $script -WorkspaceRoot $workspace -ArchiveRoot $blocked -CompactDeployTools -Apply | Out-Null } catch { $failed = $true }
if (!$failed -or !(Test-Path (Join-Path $latest 'build.py'))) { throw 'Archive failure removed source.' }
$compact = (& $script -WorkspaceRoot $workspace -ArchiveRoot $archives -CompactDeployTools -Apply | Out-String | ConvertFrom-Json)
if ($compact.removedFiles -ne 2 -or (Test-Path (Join-Path $latest 'build.py'))) { throw 'Helpers not compacted.' }
if (!(Test-Path (Join-Path $latest 'results.json')) -or !(Test-Path (Join-Path $latest 'source/app.py'))) { throw 'Evidence/source modified.' }
$zip = [IO.Compression.ZipFile]::OpenRead($compact.archive)
try {
    if (!$zip.GetEntry('deploy-test-20261205/build.py') -or !$zip.GetEntry('deploy-test-20261205/remote.py')) { throw 'Helper archive incomplete.' }
} finally { $zip.Dispose() }
Write-Output 'PASS: helper compaction, dry run, failed archive retains sources, complete archive, protected JSON/source.'

$legacy = Join-Path $workspace 'plus-access-20261211'
New-Item -ItemType Directory -Path $legacy | Out-Null
Set-Content (Join-Path $legacy 'probe.py') 'completed one-off probe'
Set-Content (Join-Path $legacy 'result.json') '{"healthy":true}'
$selection = @('plus-access-20261211/probe.py')
$plan = (& $script -WorkspaceRoot $workspace -ArchiveRoot $archives -ArchivePython $selection | Out-String | ConvertFrom-Json)
if ($plan.archiveFiles -ne 1 -or !(Test-Path (Join-Path $legacy 'probe.py'))) { throw 'Explicit Python dry run incorrect.' }
foreach ($unsafe in @('../outside.py', 'graphify-care7-20261211/keep.py', 'deploy-test-20261205/source/app.py', 'plus-access-20261211/result.json')) {
    $rejected = $false
    try { & $script -WorkspaceRoot $workspace -ArchiveRoot $archives -ArchivePython @($unsafe) | Out-Null } catch { $rejected = $true }
    if (!$rejected) { throw "Unsafe selection accepted: $unsafe" }
}
$result = (& $script -WorkspaceRoot $workspace -ArchiveRoot $archives -ArchivePython $selection -Apply | Out-String | ConvertFrom-Json)
if ($result.removedFiles -ne 1 -or (Test-Path (Join-Path $legacy 'probe.py')) -or !(Test-Path (Join-Path $legacy 'result.json'))) { throw 'Explicit Python cleanup incorrect.' }
Write-Output 'PASS: explicit old Python selection, dry run, traversal/protected/nested/non-Python rejection, retained JSON.'
