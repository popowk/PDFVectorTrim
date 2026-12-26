"""Read-only GitHub Actions test. Build a disposable older client and operate its real GUI."""
import ctypes as c
from ctypes import wintypes as w
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request

root=Path(__file__).resolve().parents[1]
repo="popowk/PDFVectorTrim"
base='https://api.github.com/repos/'+repo+'/releases/latest'

def release():
    req=urllib.request.Request(base,headers={'User-Agent':'PDFVectorTrim-smoke'})
    with urllib.request.urlopen(req,timeout=25) as resp:doc=json.load(resp)
    tag=doc['tag_name']
    if doc['draft'] or doc['prerelease'] or not tag.startswith('v'):raise ValueError('Invalid stable release')
    exe,=[a for a in doc['assets'] if a['name']=='PDFVectorTrim.exe']
    if not exe['digest'].startswith('sha256:'):raise ValueError('No digest')
    return tag[1:],exe['digest'][7:]

def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()

def main():
    if os.name!='nt' or os.environ.get('GITHUB_ACTIONS')!='true' or os.environ.get('GITHUB_REPOSITORY')!=repo:
        raise SystemExit('Designed only for a disposable Windows Actions runner')
    user=c.WinDLL('user32',use_last_error=True)
    user.SetProcessDPIAware()
    user.FindWindowW.argtypes=[w.LPCWSTR,w.LPCWSTR]
    user.FindWindowW.restype=w.HWND
    user.GetWindowThreadProcessId.argtypes=[w.HWND,c.POINTER(w.DWORD)]
    user.PostMessageW.argtypes=[w.HWND,w.UINT,w.WPARAM,w.LPARAM]
    user.GetClientRect.argtypes=[w.HWND,c.POINTER(w.RECT)]
    user.IsWindowVisible.argtypes=[w.HWND]
    def window(version,pid=None):
        hwnd=user.FindWindowW('PDFVectorTrim.Desktop.1',f'PDFVectorTrim {version}  ·  PDF 矢量优化')
        if not hwnd or not user.IsWindowVisible(hwnd):return None
        proc=w.DWORD()
        user.GetWindowThreadProcessId(hwnd,c.byref(proc))
        return hwnd if pid is None or proc.value==pid else None
    def wait_for(fn,limit):
        stop=time.monotonic()+limit
        while time.monotonic()<stop:
            result=fn()
            if result:return result
            time.sleep(.25)
        raise TimeoutError('Window or process timeout')
    def click(hwnd,x,y):
        rect=w.RECT()
        if not user.GetClientRect(hwnd,c.byref(rect)):raise OSError('Window closed')
        lp=round(x*rect.right/624)+(round(y*rect.bottom/448)<<16)
        if not (user.PostMessageW(hwnd,0x201,1,lp) and user.PostMessageW(hwnd,0x202,0,lp)):
            raise OSError('Click failed')
    version,digest=release()
    print('Target',version,digest,flush=True)
    with tempfile.TemporaryDirectory(prefix='PDFVectorTrim 更新测试 ') as temp:
        folder=Path(temp);src=folder/'sources';src.mkdir()
        for p in ('app','core','scripts'):shutil.copytree(root/p,src/p)
        shutil.copyfile(root/'runtime.lock.json',src/'runtime.lock.json')
        (src/'VERSION').write_text('0.0.0\n',encoding='ascii')
        subprocess.run([sys.executable,'scripts/build.py'],cwd=src,check=True)
        dest=folder/'App folder';dest.mkdir()
        target=dest/'PDFVectorTrim.exe'
        shutil.copyfile(src/'dist'/target.name,target)
        old=sha(target)
        marker=dest/'untouched.pdf';marker.write_bytes(b'File preservation check')
        prior=sha(marker)
        proc=subprocess.Popen([str(target)],cwd=dest)
        new=None
        try:
            h=wait_for(lambda:window('0.0.0',proc.pid),15)
            print('Invoking Check for updates',flush=True)
            click(h,410,26)
            # Retry handles a slow network. While a transfer is active these controls are disabled.
            for i in range(24):
                try:proc.wait(timeout=5);break
                except subprocess.TimeoutExpired:
                    if window('0.0.0',proc.pid):click(h,527,349)
            if proc.poll()!=0:raise RuntimeError('Old GUI did not exit after handoff')
            print('Old process exited. Waiting for new GUI.',flush=True)
            new=wait_for(lambda:window(version),90)
            time.sleep(2)
            if not window(version) or sha(target)!=digest:raise RuntimeError('Latest version did not start or digest differs')
            backups=list(dest.glob('*.bak'))
            if len(backups)!=1 or sha(backups[0])!=old:raise RuntimeError('Backup absent or changed')
            if sha(marker)!=prior:raise RuntimeError('Local file changed')
            print('PASS: GitHub check, download, verified swap, restart, backup and document preservation.',flush=True)
        finally:
            if proc.poll() is None:
                proc.terminate();proc.wait(timeout=10)
            new=new or window(version)
            if new:
                user.PostMessageW(new,0x10,0,0)
                wait_for(lambda:not window(version),12)
                time.sleep(2)
if __name__=='__main__':main()
