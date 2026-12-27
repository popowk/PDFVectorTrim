# Run only on a new GitHub-hosted Windows VM, before the publish job has write access.
param([Parameter(Mandatory=$true)][string]$Directory)

$ErrorActionPreference = 'Stop'
if ($env:GITHUB_ACTIONS -ne 'true' -or $env:RUNNER_ENVIRONMENT -ne 'github-hosted' -or
    $env:RUNNER_OS -ne 'Windows' -or $env:GITHUB_REPOSITORY -ne 'popowk/PDFVectorTrim') {
    throw 'A disposable GitHub Windows runner is required'
}
$folder = Get-Item -LiteralPath $Directory
if (!$folder.PSIsContainer -or $folder.Name -notlike 'scan-pdfvectortrim-*') {
    throw 'Invalid release staging directory'
}

$status = Get-MpComputerStatus
if (!$status.AMServiceEnabled -or !$status.AntivirusEnabled) {
    throw 'Microsoft Defender Antivirus is unavailable'
}
if (!$status.AntivirusSignatureLastUpdated -or $status.AntivirusSignatureLastUpdated -lt (Get-Date).AddDays(-7)) {
    Update-MpSignature
    $status = Get-MpComputerStatus
}
if (!$status.AntivirusSignatureLastUpdated -or $status.AntivirusSignatureLastUpdated -lt (Get-Date).AddDays(-7)) {
    throw 'Defender security intelligence is missing or stale'
}
Write-Host "Microsoft Defender $($status.AMEngineVersion), signatures $($status.AntivirusSignatureVersion)"
Start-MpScan -ScanType CustomScan -ScanPath $folder.FullName
# A remediated detection must stop publication, too.
if (@(Get-MpThreatDetection).Count -ne 0) {
    throw 'Defender recorded a detection on this runner'
}
Write-Host 'Microsoft Defender completed the release directory scan'
