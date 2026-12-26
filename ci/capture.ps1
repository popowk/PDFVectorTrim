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
$path = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Themes\Personalize'
if (!(Test-Path $path)) { New-Item $path -Force | Out-Null }
$prior = (Get-Item $path).GetValue('AppsUseLightTheme')
$dest = New-Item -ItemType Directory -Force -Path build/screens
$proc = Start-Process '.\dist\PDFVectorTrim.exe' -PassThru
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
    if ($rect.w * 400 -ne $rect.h * 624) { throw 'Unexpected window dimensions' }
    Write-Host "Client size $($rect.w) x $($rect.h)"
    foreach ($i in 0,1) {
        New-ItemProperty $path -Name AppsUseLightTheme -PropertyType DWord -Value $i -Force | Out-Null
        [ScreenCheck]::SendMessageW($h,0x1a,0,0) | Out-Null
        Start-Sleep -Milliseconds 200
        $bitmap = [Drawing.Bitmap]::new($rect.w,$rect.h)
        $g = [Drawing.Graphics]::FromImage($bitmap)
        $dc = $g.GetHdc()
        try { $ok = [ScreenCheck]::PrintWindow($h,$dc,1) } finally { $g.ReleaseHdc($dc);$g.Dispose() }
        $name = @('dark','light')[$i]
        $brightness = $bitmap.GetPixel(15,15).GetBrightness()
        $bitmap.Save((Join-Path $dest.FullName "$name.png"),[Drawing.Imaging.ImageFormat]::Png)
        $bitmap.Dispose()
        Write-Host "$name brightness $brightness"
        if (!$ok -or [int]($brightness -gt 0.5) -ne $i) { throw 'Unexpected theme' }
    }
} finally {
    if ($null -eq $prior) { Remove-ItemProperty $path -Name AppsUseLightTheme -ErrorAction SilentlyContinue }
    else { New-ItemProperty $path -Name AppsUseLightTheme -Value $prior -PropertyType DWord -Force | Out-Null }
    if (!$proc.HasExited) { $proc.CloseMainWindow() | Out-Null }
}
