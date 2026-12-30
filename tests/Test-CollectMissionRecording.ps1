#requires -Version 5.1
[CmdletBinding()]
param()
Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
$collector = Join-Path (Split-Path -Parent $PSScriptRoot) 'tools/collect-mission-recording.ps1'
$canonical = Join-Path (Split-Path -Parent $PSScriptRoot) 'AutoplayXCom2/Diagnostics/Collect-MissionRecording.ps1'
$tokens = $null
$errors = $null
[void] [System.Management.Automation.Language.Parser]::ParseFile($collector, [ref] $tokens, [ref] $errors)
if ($errors.Count -gt 0) { throw ($errors.Message -join '; ') }
[void] [System.Management.Automation.Language.Parser]::ParseFile($canonical, [ref] $tokens, [ref] $errors)
if ($errors.Count -gt 0) { throw ($errors.Message -join '; ') }
Add-Type -AssemblyName System.IO.Compression.FileSystem
function Assert-True([bool] $Condition, [string] $Message) {
    <#
    .SYNOPSIS
    Fail the disposable fixture when a collector contract was violated.
    #>
    if (!$Condition) { throw $Message }
}
function Assert-Retained([scriptblock] $Act, [string] $Case, [string] $Expected = '') {
    <#
    .SYNOPSIS
    Demand a terminating error and a byte-identical disposable test log.
    #>
    $before = (Get-FileHash -LiteralPath $launch).Hash
    $failed = $false
    try { & $Act }
    catch {
        if ($Expected -and !$_.Exception.Message.Contains($Expected)) { throw }
        $failed = $true
    }
    Assert-True $failed "Expected refusal: $Case"
    Assert-True ((Get-FileHash -LiteralPath $launch).Hash -eq $before) "Changed source: $Case"
}
$fixture = Join-Path ([IO.Path]::GetTempPath()) ('APX mission collector ' + [Guid]::NewGuid().ToString('N'))
$logs = Join-Path $fixture 'Logs with spaces'
New-Item -ItemType Directory -Path $logs -Force | Out-Null
try {
    $launch = Join-Path $logs 'Launch.log'
    [IO.File]::WriteAllText($launch, 'APXREC|v=1|session=s1|seq=1|event=start')
    [IO.File]::WriteAllText((Join-Path $logs 'Launch-backup-old.log'), 'old backup')
    [IO.File]::WriteAllText((Join-Path $logs 'Launch-backup-new.log'), 'new backup')
    [IO.File]::SetLastWriteTimeUtc((Join-Path $logs 'Launch-backup-old.log'), [DateTime]::UtcNow.AddHours(-2))
    [IO.File]::SetLastWriteTimeUtc((Join-Path $logs 'Launch-backup-new.log'), [DateTime]::UtcNow.AddHours(-1))
    [IO.File]::WriteAllText((Join-Path $logs 'Unrelated.log'), 'must not collect')
    [IO.File]::WriteAllText((Join-Path $logs 'XComGame.uc'), 'must not collect')
    $save = Join-Path $fixture 'TestSave.XComSave'
    [IO.File]::WriteAllText($save, 'explicit save fixture')
    $originalHash = (Get-FileHash -LiteralPath $launch).Hash
    $output = Join-Path $fixture 'Output/report.zip'
    & $collector -LogDirectory $logs -OutputPath $output -BackupLogs 1
    $archive = [IO.Compression.ZipFile]::OpenRead($output)
    try {
        $names = @($archive.Entries | ForEach-Object { $_.FullName.Replace('\', '/') })
        Assert-True ($names.Count -eq 3) 'Unexpected default report payload.'
        foreach ($name in @('Logs/Launch.log', 'Logs/Launch-backup-new.log', 'manifest.json')) {
            Assert-True ($names -contains $name) "Missing report entry $name"
        }
        $reader = [IO.StreamReader]::new($archive.GetEntry('manifest.json').Open())
        try { $manifest = $reader.ReadToEnd() | ConvertFrom-Json } finally { $reader.Dispose() }
        Assert-True ($manifest.files.Count -eq 2) 'Manifest file count incorrect.'
        $entry = @($manifest.files | Where-Object path -eq 'Logs/Launch.log')[0]
        Assert-True ($entry.sha256 -eq $originalHash.ToLowerInvariant()) 'Manifest hash does not match source snapshot.'
        Assert-True ($entry.bytes -eq (Get-Item -LiteralPath $launch).Length) 'Manifest byte count incorrect.'
    }
    finally { $archive.Dispose() }
    Assert-True ((Get-FileHash -LiteralPath $launch).Hash -eq $originalHash) 'Source log modified.'
    $outputHash = (Get-FileHash -LiteralPath $output).Hash
    $refused = $false
    try { & $collector -LogDirectory $logs -OutputPath $output } catch { $refused = $true }
    Assert-True $refused 'Existing report overwritten.'
    Assert-True ((Get-FileHash -LiteralPath $output).Hash -eq $outputHash) 'Existing report bytes changed.'
    $withSave = Join-Path $fixture 'with-save.zip'
    & $canonical -LogDirectory $logs -OutputPath $withSave -BackupLogs 0 -SavePath $save
    $archive = [IO.Compression.ZipFile]::OpenRead($withSave)
    try {
        Assert-True (@($archive.Entries | Where-Object { $_.FullName.Replace('\', '/') -eq 'Save/TestSave.XComSave' }).Count -eq 1) 'Explicitly selected save missing.'
        Assert-True ($archive.Entries.Count -eq 3) 'Optional save payload count incorrect.'
    }
    finally { $archive.Dispose() }
    $missing = Join-Path $fixture 'missing.zip'
    $emptyLogs = Join-Path $fixture 'EmptyLogs'
    New-Item -ItemType Directory -Path $emptyLogs | Out-Null
    $refused = $false
    try { & $collector -LogDirectory $emptyLogs -OutputPath $missing } catch { $refused = $true }
    Assert-True $refused 'Missing Launch.log accepted.'
    Assert-True (!(Test-Path -LiteralPath $missing)) 'Missing logs produced report.'
    $invalidSave = Join-Path $fixture 'invalid-save.zip'
    $refused = $false
    try { & $collector -LogDirectory $logs -OutputPath $invalidSave -SavePath $launch } catch { $refused = $true }
    Assert-True $refused 'Arbitrary non-save file accepted.'
    Assert-True (!(Test-Path -LiteralPath $invalidSave)) 'Invalid save produced report.'
    # Load the shipped functions and preserve a known-good stage for failure injection.
    $reference = Join-Path $fixture 'known.zip'
    . $canonical -LogDirectory $logs -OutputPath $reference -BackupLogs 0
    Initialize-LogRemoval
    $initial = [IO.File]::ReadAllText($launch)
    $windowsHost = [Environment]::OSVersion.Platform -eq [PlatformID]::Win32NT
    $bad = Join-Path $fixture 'bad.zip'
    [IO.File]::WriteAllText($bad, 'not a zip')
    Assert-Retained { Remove-ArchivedLaunchLog $logs $bad $manifestText $manifestFiles } 'corrupt report'
    Assert-Retained { Remove-ArchivedLaunchLog $logs $reference ($manifestText.Replace('sha256','sha257')) $manifestFiles } 'manifest mismatch' 'ZIP manifest changed'
    [IO.File]::WriteAllText($launch, $initial.Replace('s1', 's2'))
    Assert-Retained { Remove-ArchivedLaunchLog $logs $reference $manifestText $manifestFiles } 'same-size replacement'
    [IO.File]::AppendAllText($launch, ' more')
    Assert-Retained { Remove-ArchivedLaunchLog $logs $reference $manifestText $manifestFiles } 'newer data'
    $changed = Join-Path $fixture 'changed.zip'
    [IO.File]::Copy($reference, $changed)
    $zip = [IO.Compression.ZipFile]::Open($changed, [IO.Compression.ZipArchiveMode]::Update)
    try {
        $entry = @($zip.Entries | Where-Object { $_.Name -eq 'Launch.log' })[0]
        $edit = $entry.Open()
        try { $edit.WriteByte(90) } finally { $edit.Dispose() }
    }
    finally { $zip.Dispose() }
    [IO.File]::WriteAllText($launch, $initial)
    Assert-Retained { Remove-ArchivedLaunchLog $logs $changed $manifestText $manifestFiles } 'tampered payload' 'ZIP contents changed'
    Assert-Retained { & $collector -LogDirectory $logs -OutputPath $reference -RemoveLaunchLog } 'already exists' 'Output already exists'
    $busy = Join-Path $fixture 'busy.zip'
    Assert-Retained {
        $writer = [IO.File]::Open($launch, 'Open', 'ReadWrite', 'ReadWrite')
        try { & $collector -LogDirectory $logs -OutputPath $busy -RemoveLaunchLog }
        finally { $writer.Dispose() }
    } 'active writer' 'Launch.log was not removed'
    Assert-True ([IO.File]::Exists($busy)) 'Live log snapshot not preserved.'

    $clean = Join-Path $fixture 'clean.zip'
    if ($windowsHost) {
        & $collector -LogDirectory $logs -OutputPath $clean -RemoveLaunchLog
        Assert-True (![IO.File]::Exists($launch)) 'Launch.log was not removed.'
        [IO.File]::WriteAllText($launch, 'second game')
        $second = Join-Path $fixture 'second.zip'
        & $canonical -LogDirectory $logs -OutputPath $second -RemoveLaunchLog -BackupLogs 1 -SavePath $save
        Assert-True (![IO.File]::Exists($launch)) 'Installed entry point did not remove the log.'
        $zip = [IO.Compression.ZipFile]::OpenRead($second)
        try { Assert-True ($zip.Entries.Count -eq 4) 'Explicit backup/save selection ignored.' }
        finally { $zip.Dispose() }
    }
    else {
        Assert-Retained { & $collector -LogDirectory $logs -OutputPath $clean -RemoveLaunchLog } 'non-Windows host' 'requires Windows'
    }
    $zip = [IO.Compression.ZipFile]::OpenRead($clean)
    try {
        Assert-True ($zip.Entries.Count -eq 2) 'Cleanup mode included old battles.'
        $record = @($zip.Entries | Where-Object { $_.Name -eq 'Launch.log' })[0]
        $reader = [IO.StreamReader]::new($record.Open())
        try { Assert-True ($reader.ReadToEnd() -ceq $initial) 'Wrong Launch.log in published ZIP.' }
        finally { $reader.Dispose() }
    }
    finally { $zip.Dispose() }
    Assert-True ([IO.File]::ReadAllText($save) -ceq 'explicit save fixture') 'Save modified.'
    Assert-True ((Get-FileHash -LiteralPath $output).Hash -eq $outputHash) 'Earlier ZIP changed.'
    foreach ($name in @('old', 'new')) {
        Assert-True ([IO.File]::ReadAllText((Join-Path $logs "Launch-backup-$name.log")) -ceq "$name backup") 'Backup changed.'
    }
    Write-Host "PASS: archive validation, retention on error, cleanup defaults. Windows deletion tested: $windowsHost."
    Write-Host 'PASS: collector parses; log-only snapshot, newest bounded backups, manifest hashes, optional explicit save, source preservation, overwrite refusal and missing-log checks.'
}
finally { Remove-Item -LiteralPath $fixture -Recurse -Force }

# Exercise the exact executable used by the installed command on Windows CI.
if ($windowsHost -and $PSVersionTable.PSEdition -eq 'Core') {
    & powershell.exe -NoProfile -ExecutionPolicy Bypass -File $PSCommandPath
    if ($LASTEXITCODE -ne 0) { throw 'Windows PowerShell collector checks failed.' }
}
