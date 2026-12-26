"""Exercise ZIP updates and an actual Windows relaunch, inside a temporary hosted CI client."""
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
sys.path.insert(0,str(root/'core'))
import updates as u

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def fixture(folder):
    """Feed the exact production ZIP through the updater in a disposable build only."""
    package=root/'dist'/u.ARCHIVE
    version=u.CURRENT
    url=f'https://github.com/{u.REPO}/releases/download/v{version}/{u.ARCHIVE}'
    doc={'tag_name':'v'+version,'draft':False,'prerelease':False,'assets':[{
        'name':u.ARCHIVE,'state':'uploaded','size':package.stat().st_size,
        'digest':'sha256:'+sha(package),'browser_download_url':url}]}
    meta=folder/'release.json'
    meta.write_text(json.dumps(doc),encoding='utf-8')
    transport=f"""
def request(url):
    if url==API:return Path({str(meta)!r}).open('rb')
    if url=={url!r}:return Path({str(package)!r}).open('rb')
    raise AssertionError('Unexpected request in test')
"""
    return version,sha(root/'dist'/u.EXE),transport

def public_release():
    with u.request(u.API) as r:info=u.parse(json.load(r),local='0.0.0')
    if not info:raise ValueError('No public version')
    with u.request(info.url) as response, tempfile.TemporaryFile() as stream:
        data=response.read(u.MAX_SIZE+1)
        if len(data)!=info.size or u.sha(data)!=info.sha:raise ValueError('Release download mismatch')
        stream.write(data)
        digest=u.sha(u.read_package(stream,info.version))
    return info.version,digest,''

def disposable(folder,transport):
    src=folder/'test-client'
    src.mkdir()
    for name in ('app','core','scripts','docs'):shutil.copytree(root/name,src/name)
    shutil.copyfile(root/'runtime.lock.json',src/'runtime.lock.json')
    if (root/'build/deps').is_dir():shutil.copytree(root/'build/deps',src/'build/deps')
    if transport:
        f=src/'core'/'updates.py'
        s=f.read_text(encoding='utf-8')
        f.write_text(s.replace('def latest(fetch=request):',transport+'\ndef latest(fetch=request):'),encoding='utf-8')
    # Unattended CI has no user to grant a Windows security prompt. Cancel
    # only in this disposable client. Never substitute a successful scan.
    f=src/'core'/'updates.py'
    s=f.read_text(encoding='utf-8')
    f.write_text(s.replace('def progress(key,msg):',
        '''def progress(key,msg):
    if msg=='等待 Windows 安全确认':
        raise winsafety.SecurityError('测试用户取消 Windows 安全确认')'''),encoding='utf-8')
    # Expose UI status only in this test client's window caption. Do not alter production builds.
    f=src/'app'/'main.c'
    s=f.read_text(encoding='utf-8')
    s=s.replace('updateStart(apply);','updateStart(apply);SetWindowTextW(window,L"working");')
    s=s.replace('updateEvent((unsigned)wp,(const wchar_t*)lp);','updateEvent((unsigned)wp,(const wchar_t*)lp);SetWindowTextW(h,updateMessage);')
    s=s.replace('case UPDATE_FINISH:updateEnd();','case UPDATE_FINISH:updateEnd();SetWindowTextW(h,updateState==UP_NEW?L"ready":updateMessage);')
    f.write_text(s,encoding='utf-8')
    (src/'VERSION').write_text('0.0.0\n',encoding='ascii')
    subprocess.run([sys.executable,'scripts/build.py'],cwd=src,check=True)
    dest=folder/'App folder'
    dest.mkdir()
    target=dest/u.EXE
    shutil.copyfile(src/'dist'/u.EXE,target)
    return target

def probe_host(folder):
    """Check whether this hosted agent can scan ordinary text, independently of the application."""
    control=folder/'scan-control.txt'
    control.write_bytes(b'PDFVectorTrim CI - a plain text control document.\r\n')
    try:
        u.winsafety.scan(control.read_bytes(),str(control))
        print('Windows AMSI accepted plain text',flush=True)
        return None
    except u.winsafety.SecurityError as exc:
        message=str(exc)
        if message.startswith(('Windows 未完成扫描，','Windows 安全扫描服务不可用，')):
            print('Windows scan unavailable for independent plain text control:',message,flush=True)
            return message
        raise
    finally:
        control.unlink(missing_ok=True)

def main():
    if os.name!='nt' or os.environ.get('RUNNER_ENVIRONMENT')!='github-hosted' or os.environ.get('GITHUB_REPOSITORY')!=u.REPO:
        raise SystemExit('Designed only for a disposable Windows Actions runner')
    sys.stdout.reconfigure(encoding='utf-8',errors='replace')
    user=c.WinDLL('user32',use_last_error=True)
    user.SetProcessDPIAware()
    user.FindWindowW.argtypes=[w.LPCWSTR,w.LPCWSTR]
    user.FindWindowW.restype=w.HWND
    user.GetWindowThreadProcessId.argtypes=[w.HWND,c.POINTER(w.DWORD)]
    user.SendMessageW.argtypes=[w.HWND,w.UINT,w.WPARAM,w.LPARAM]
    user.PostMessageW.argtypes=[w.HWND,w.UINT,w.WPARAM,w.LPARAM]
    user.GetClientRect.argtypes=[w.HWND,c.POINTER(w.RECT)]
    user.IsWindowVisible.argtypes=[w.HWND]
    user.GetWindowTextW.argtypes=[w.HWND,w.LPWSTR,c.c_int]
    def caption(h):
        b=c.create_unicode_buffer(1024)
        user.GetWindowTextW(h,b,len(b))
        return b.value
    def window(pid=None):
        hwnd=user.FindWindowW('PDFVectorTrim.Desktop.1',None)
        if not hwnd or not user.IsWindowVisible(hwnd):return None
        proc=w.DWORD()
        user.GetWindowThreadProcessId(hwnd,c.byref(proc))
        return hwnd if pid is None or proc.value==pid else None
    def wait_for(fn,limit):
        stop=time.monotonic()+limit
        while time.monotonic()<stop:
            result=fn()
            if result:return result
            time.sleep(.2)
        raise TimeoutError('Window or process timeout')
    def click(hwnd,x,y):
        rect=w.RECT()
        if not user.GetClientRect(hwnd,c.byref(rect)):raise OSError('Window closed')
        lp=round(x*rect.right/624)+(round(y*rect.bottom/400)<<16)
        user.SendMessageW(hwnd,0x201,1,lp)
        user.SendMessageW(hwnd,0x202,0,lp)
    with tempfile.TemporaryDirectory(prefix='VT 更新 ') as temp:
        folder=Path(temp)
        version,digest,transport=fixture(folder) if sys.argv[1:]==['--local'] else public_release()
        print('Target',version,digest,flush=True)
        target=disposable(folder,transport)
        dest=target.parent
        old=sha(target)
        normalized=u.local_executable(str(target))
        print('Test path normalized:',normalized!=target,'same file:',normalized.samefile(target),flush=True)
        host_error=probe_host(folder)
        marker=dest/'untouched.pdf';marker.write_bytes(b'File preservation check')
        prior=sha(marker)
        proc=subprocess.Popen([str(target)],cwd=dest)
        try:
            h=wait_for(lambda:window(proc.pid),15)
            click(h,410,26)
            until=time.monotonic()+(50 if transport else 270)
            started=False;previous=None
            while proc.poll() is None and time.monotonic()<until:
                state=caption(h)
                if state!=previous:
                    print('GUI status',state,flush=True)
                    previous=state
                if not started and state=='ready':
                    click(h,527,349)
                    started=True
                # Treat a system outage only as a test of the blocked path. This
                # requires the exact same failure on a separate benign input.
                # A detection or an unexplained app-specific failure is fatal.
                if started and (state=='测试用户取消 Windows 安全确认' or
                                (host_error and state==host_error)):
                    if proc.poll() is not None or sha(target)!=old or sha(marker)!=prior:
                        raise RuntimeError('Prior files changed on cancelled security check')
                    wait_for(lambda:set(dest.iterdir())=={target,marker},8)
                    print('PASS Windows refusal verified: prior app and artwork intact; no replacement. Successful upgrade was not exercised.',flush=True)
                    return
                if state and any(t in state for t in ('失败','拒绝','错误','异常','取消','已停止','无法','未能','不匹配','请将','请把','目录联接','暂时','不完整','未替换')):break
                time.sleep(.25)
            if not started or proc.poll()!=0:raise RuntimeError('Update handoff failed')
            wait_for(window,80)
            time.sleep(2)
            if not window() or sha(target)!=digest:raise RuntimeError('New process or binary mismatch')
            backups=list(dest.glob('*.bak'))
            if len(backups)!=1 or sha(backups[0])!=old:raise RuntimeError('Backup absent or changed')
            if sha(marker)!=prior:raise RuntimeError('Local file changed')
            if set(dest.iterdir())!={target,marker,backups[0]}:raise RuntimeError('Unexpected temporary file after update')
            print('PASS ZIP update, verified replacement, real restart, backup, cleanup and file preservation.',flush=True)
        finally:
            if proc.poll() is None:
                proc.terminate();proc.wait(timeout=10)
            new=window()
            if new:
                user.PostMessageW(new,0x10,0,0)
                wait_for(lambda:not window(),12)
                time.sleep(1)
if __name__=='__main__':main()
