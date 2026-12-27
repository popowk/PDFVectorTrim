# A temporary GitHub-hosted Windows user. Never capture the desktop or other windows.
$ErrorActionPreference = 'Stop'
if ($env:GITHUB_ACTIONS -ne 'true' -or $env:RUNNER_ENVIRONMENT -ne 'github-hosted' -or $env:RUNNER_OS -ne 'Windows') {
    throw 'Only for a disposable Windows GitHub runner'
}
Add-Type -AssemblyName System.Drawing
Add-Type @'
using System;
using System.Runtime.InteropServices;
public static class ScreenCheck {
    [DllImport("user32.dll")] public static extern IntPtr SendMessageW(IntPtr h,uint m,IntPtr w,IntPtr l);
    [DllImport("user32.dll")] public static extern bool PrintWindow(IntPtr h,IntPtr dc,uint flags);
    [DllImport("user32.dll")] public static extern bool GetClientRect(IntPtr h,out Rect r);
    public struct Rect { public int x,y,w,h; }
}
'@
function Invoke-WindowClick([int]$x, [int]$y) {
    $point = [int]($x * $rect.w / 624) + ([int]($y * $rect.h / 400) -shl 16)
    [ScreenCheck]::SendMessageW($h,0x201,1,$point) | Out-Null
    [ScreenCheck]::SendMessageW($h,0x202,0,$point) | Out-Null
}

function Save-WindowImage([string]$name, [int]$theme, [bool]$versionPage) {
    $bitmap = [Drawing.Bitmap]::new($rect.w,$rect.h)
    try {
        $g = [Drawing.Graphics]::FromImage($bitmap)
        $dc = $g.GetHdc()
        try { $ok = [ScreenCheck]::PrintWindow($h,$dc,1) } finally { $g.ReleaseHdc($dc);$g.Dispose() }
        $brightness = $bitmap.GetPixel(15,15).GetBrightness()
        if (!$ok -or [int]($brightness -gt 0.5) -ne $theme) { throw "Unexpected theme on $name" }
        # The primary button is at the bottom right only on the version page.
        $pixel = $bitmap.GetPixel([int](476 * $rect.w / 624), [int](339 * $rect.h / 400))
        if (($pixel.B - $pixel.R -gt 65) -ne $versionPage) { throw "Unexpected navigation on $name" }
        $bitmap.Save((Join-Path $dest.FullName "$name.png"),[Drawing.Imaging.ImageFormat]::Png)
        Write-Host "$name brightness $brightness"
    } finally { $bitmap.Dispose() }
}

function Get-FileSnapshot {
    Get-ChildItem -LiteralPath $testDir.FullName -Force -File -Recurse | Sort-Object FullName | ForEach-Object {
        "$($_.FullName) $($_.LastWriteTimeUtc.Ticks) $((Get-FileHash -LiteralPath $_.FullName -Algorithm SHA256).Hash)"
    }
}

$path = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Themes\Personalize'
if (!(Test-Path $path)) { New-Item $path -Force | Out-Null }
$prior = (Get-Item $path).GetValue('AppsUseLightTheme')
$dest = New-Item -ItemType Directory -Force -Path build/screens
$testDir = New-Item -ItemType Directory -Path (Join-Path $env:RUNNER_TEMP ([guid]::NewGuid().ToString()))
$exe = Join-Path $testDir.FullName 'PDFVectorTrim.exe'
Copy-Item '.\dist\PDFVectorTrim.exe' $exe
Set-Content (Join-Path $testDir.FullName 'untouched.pdf') -Value 'File preservation marker'
$before = Get-FileSnapshot
$proc = Start-Process $exe -WorkingDirectory $testDir.FullName -PassThru
try {
    for ($i=0; $i -lt 60; $i++) {
        Start-Sleep -Milliseconds 200
        $proc.Refresh()
        $h = $proc.MainWindowHandle
        if ($h -ne 0) { break }
    }
    if (!$h) { throw 'Could not find our own window' }
    $rect = New-Object ScreenCheck+Rect
    if (![ScreenCheck]::GetClientRect($h,[ref]$rect)) { throw 'Missing client rectangle' }
    if ([math]::Abs($rect.w * 400 - $rect.h * 624) -gt 512) { throw 'Unexpected window dimensions' }
    Write-Host "Client size $($rect.w) x $($rect.h)"
    foreach ($i in 0,1) {
        New-ItemProperty $path -Name AppsUseLightTheme -PropertyType DWord -Value $i -Force | Out-Null
        [ScreenCheck]::SendMessageW($h,0x1a,0,0) | Out-Null
        Start-Sleep -Milliseconds 200
        $name = @('dark','light')[$i]
        Save-WindowImage $name $i $false
        Invoke-WindowClick 410 26
        Save-WindowImage "$name-version" $i $true
        # Navigate back without activating a browser or downloading a release.
        if ($i -eq 0) { Invoke-WindowClick 72 349 }
        else { [ScreenCheck]::SendMessageW($h,0x100,0x1b,0) | Out-Null }
        Save-WindowImage "$name-back" $i $false
    }
    if (!$proc.CloseMainWindow() -or !$proc.WaitForExit(10000) -or $proc.ExitCode -ne 0) {
        throw 'The same process must close normally'
    }
    if (Compare-Object $before (Get-FileSnapshot)) { throw 'Application or artwork directory changed' }
    Write-Host 'PASS version page, Back, Esc, theme switching, executable and artwork preservation'
} finally {
    if ($null -eq $prior) { Remove-ItemProperty $path -Name AppsUseLightTheme -ErrorAction SilentlyContinue }
    else { New-ItemProperty $path -Name AppsUseLightTheme -Value $prior -PropertyType DWord -Force | Out-Null }
    if (!$proc.HasExited) { $proc.CloseMainWindow() | Out-Null }
}
