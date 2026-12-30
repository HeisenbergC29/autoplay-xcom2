#requires -Version 5.1
<#
.SYNOPSIS
Collect WOTC mission logs with the same script shipped in the installed mod.
.PARAMETER RemoveLaunchLog
After closing the game on Windows, verify the published ZIP and remove only
the unchanged Launch.log. This mode defaults to zero backup logs.
#>
[CmdletBinding()]
param(
    [string] $LogDirectory,
    [string] $OutputPath,
    [string] $SavePath,
    [ValidateRange(0, 5)][int] $BackupLogs,
    [switch] $RemoveLaunchLog
)
Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
$collector = Join-Path (Split-Path -Parent $PSScriptRoot) 'AutoplayXCom2/Diagnostics/Collect-MissionRecording.ps1'
& $collector @PSBoundParameters
