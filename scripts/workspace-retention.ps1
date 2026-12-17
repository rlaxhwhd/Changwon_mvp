param(
    [string]$WorkspaceRoot = (Join-Path $PSScriptRoot '../_workspace'),
    [string]$ArchiveRoot = 'D:\ProjectCleanup\Changwon_mvp-main',
    [ValidateRange(1, 100)][int]$Keep = 3,
    [switch]$CompactDeployTools,
    [string[]]$ArchivePython = @(),
    [switch]$Apply
)
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.IO.Compression
Add-Type -AssemblyName System.IO.Compression.FileSystem
$root = [IO.Path]::GetFullPath($WorkspaceRoot).TrimEnd('\', '/')
$destination = [IO.Path]::GetFullPath($ArchiveRoot).TrimEnd('\', '/')
if (!(Test-Path -LiteralPath $root)) { return }
if ($destination.StartsWith($root + [IO.Path]::DirectorySeparatorChar, [StringComparison]::OrdinalIgnoreCase) -or $destination -eq $root) {
    throw 'Archive destination must be outside the workspace.'
}
function Assert-SafePath([string]$path) {
    $full = [IO.Path]::GetFullPath($path)
    if (!$full.StartsWith($root + [IO.Path]::DirectorySeparatorChar, [StringComparison]::OrdinalIgnoreCase)) { throw "Outside workspace: $full" }
    $cursor = $full
    while ($cursor -and $cursor.Length -ge $root.Length) {
        if ([IO.File]::GetAttributes($cursor) -band [IO.FileAttributes]::ReparsePoint) { throw "Link excluded: $cursor" }
        $cursor = [IO.Path]::GetDirectoryName($cursor)
    }
}
function Get-SafeFiles([string]$directory) {
    Assert-SafePath $directory
    foreach ($child in Get-ChildItem -LiteralPath $directory -Force) {
        Assert-SafePath $child.FullName
        if ($child.PSIsContainer) { Get-SafeFiles $child.FullName } else { $child }
    }
}
$deployments = @(Get-ChildItem -LiteralPath $root -Directory | Where-Object Name -Match '^deploy-.+-\d{8}$' |
    Sort-Object @{Expression={ if ($_.Name -match '(\d{8})$') { $Matches[1] } };Descending=$true}, @{Expression='LastWriteTimeUtc';Descending=$true}, Name)
$oldDeployments = @($deployments | Select-Object -Skip $Keep)
$backups = @(foreach ($name in @('db-backups', 'backups')) {
    $directory = Join-Path $root $name
    if (Test-Path -LiteralPath $directory) { Get-SafeFiles $directory | Where-Object Extension -eq '.dump' }
})
$backups = @($backups | Sort-Object @{Expression='LastWriteTimeUtc';Descending=$true}, FullName)
$files = @(@($oldDeployments | ForEach-Object { Get-SafeFiles $_.FullName }) + @($backups | Select-Object -Skip $Keep))
if ($CompactDeployTools) {
    # Only top-level ad-hoc deployment helpers. Keep frozen source, evidence JSON,
    # SQL, dumps, image archives and graph/tool data intact.
    $helpers = @(foreach ($directory in ($deployments | Select-Object -First $Keep)) {
        Assert-SafePath $directory.FullName
        Get-ChildItem -LiteralPath $directory.FullName -File -Filter '*.py' | ForEach-Object {
            Assert-SafePath $_.FullName
            $_
        }
    })
    $files = @(@($files) + $helpers | Sort-Object FullName -Unique)
}
foreach ($relative in $ArchivePython) {
    # Explicitly reviewed, one-off helpers only; no recursive Python sweep.
    if ($relative -notmatch '^[a-z0-9][a-z0-9_-]*-\d{8}[\\/][a-zA-Z0-9_.-]+\.py$' -or
        $relative -match '^(graphify|baseline|tools|source|tests)[-_]') {
        throw "Only explicit dated-work-folder Python helpers may be archived: $relative"
    }
    $path = Join-Path $root $relative
    Assert-SafePath $path
    $helper = Get-Item -LiteralPath $path -Force
    if ($helper.PSIsContainer) { throw "Expected a Python file: $relative" }
    $files = @(@($files) + @($helper) | Sort-Object FullName -Unique)
}
$plan = [ordered]@{
    keepDeployments = @($deployments | Select-Object -First $Keep -ExpandProperty Name)
    keepBackups = @($backups | Select-Object -First $Keep | ForEach-Object FullName)
    archiveFiles = $files.Count
    archiveBytes = [long](($files | Measure-Object Length -Sum).Sum)
}
if (!$Apply -or !$files.Count) { $plan | ConvertTo-Json -Depth 4; return }
# Refuse tracked source files even if someone accidentally places them in a deployment bundle.
$repo = [IO.Path]::GetDirectoryName($root)
if (Test-Path -LiteralPath (Join-Path $repo '.git')) {
    $tracked = @(git -C $repo ls-files -- _workspace)
    if ($LASTEXITCODE -ne 0) { throw 'Could not check tracked workspace files.' }
    foreach ($file in $files) {
        $relative = '_workspace/' + $file.FullName.Substring($root.Length + 1).Replace('\', '/')
        if ($relative -in $tracked) { throw "Tracked file excluded: $relative" }
    }
}
New-Item -ItemType Directory -Path $destination -Force | Out-Null
$lock = [IO.File]::Open((Join-Path $destination '.retention.lock'), [IO.FileMode]::OpenOrCreate, [IO.FileAccess]::ReadWrite, [IO.FileShare]::None)
try {
$archive = Join-Path $destination ('history-' + [DateTime]::UtcNow.ToString('yyyyMMdd-HHmmss-fffffff') + '.zip')
$manifest = [Collections.Generic.List[object]]::new()
$zip = [IO.Compression.ZipFile]::Open($archive, [IO.Compression.ZipArchiveMode]::Create)
try {
    foreach ($file in $files) {
        Assert-SafePath $file.FullName
        $relative = $file.FullName.Substring($root.Length + 1).Replace('\', '/')
        $hash = (Get-FileHash -LiteralPath $file.FullName -Algorithm SHA256).Hash
        [IO.Compression.ZipFileExtensions]::CreateEntryFromFile($zip, $file.FullName, $relative, [IO.Compression.CompressionLevel]::Fastest) | Out-Null
        $manifest.Add([pscustomobject]@{ path=$relative; bytes=$file.Length; ticks=$file.LastWriteTimeUtc.Ticks; sha256=$hash })
    }
} finally { $zip.Dispose() }
# Fully read and hash the archive before deleting even one source file.
$zip = [IO.Compression.ZipFile]::OpenRead($archive)
try {
    foreach ($row in $manifest) {
        $entry = $zip.GetEntry($row.path)
        if (!$entry -or $entry.Length -ne $row.bytes) { throw "Archive size mismatch: $($row.path)" }
        $stream = $entry.Open()
        $sha = [Security.Cryptography.SHA256]::Create()
        try { $hash = [BitConverter]::ToString($sha.ComputeHash($stream)).Replace('-', '') }
        finally { $sha.Dispose(); $stream.Dispose() }
        if ($hash -ne $row.sha256) { throw "Archive hash mismatch: $($row.path)" }
    }
} finally { $zip.Dispose() }
$manifest | ConvertTo-Json -Depth 4 | Set-Content -LiteralPath ($archive + '.manifest.json') -Encoding UTF8
$removed = 0
foreach ($row in $manifest) {
    $path = Join-Path $root $row.path
    Assert-SafePath $path
    $source = Get-Item -LiteralPath $path -Force
    if ($source.Length -ne $row.bytes -or $source.LastWriteTimeUtc.Ticks -ne $row.ticks -or
        (Get-FileHash -LiteralPath $path -Algorithm SHA256).Hash -ne $row.sha256) {
        throw "Source changed after archive; retained: $path"
    }
    Remove-Item -LiteralPath $path
    $removed++
}
# Remove only empty directories; never recursively delete a deployment or touch new files.
foreach ($directory in $oldDeployments) {
    $dirs = @($directory) + @(Get-ChildItem -LiteralPath $directory.FullName -Directory -Recurse)
    foreach ($dir in ($dirs | Sort-Object { $_.FullName.Length } -Descending)) {
        Assert-SafePath $dir.FullName
        if (@(Get-ChildItem -LiteralPath $dir.FullName -Force).Count -eq 0) { Remove-Item -LiteralPath $dir.FullName }
    }
}
$plan.archive = $archive
$plan.removedFiles = $removed
$plan | ConvertTo-Json -Depth 4
} finally { $lock.Dispose() }
