"""Locate Illustrator without COM, registry writes or a PDF file association."""
from __future__ import annotations
import ctypes as c, os, re, subprocess
from contextlib import contextmanager, ExitStack
from ctypes import wintypes as w
from pathlib import Path
from publisher import locked_file, verified_signer, TrustFailure

ADOBE_ORGANIZATIONS = frozenset(('Adobe Inc.', 'Adobe Systems Incorporated'))
VERIFY_ERROR = '副本已保存，无法确认 Illustrator 的 Adobe 签名。'
PATH_ERROR = '副本已保存，无法确认 Illustrator 的本机路径或访问权限。'


class UnverifiedProgram(ValueError):
    pass


@contextmanager
def checked_program(path):
    if not path.is_absolute() or path.name.lower() != 'illustrator.exe':
        raise UnverifiedProgram(PATH_ERROR)
    with ExitStack() as files:
        try:
            handle = files.enter_context(locked_file(path))
        except (AttributeError, OSError, ValueError, c.ArgumentError) as ex:
            raise UnverifiedProgram(PATH_ERROR) from ex
        try:
            v = version(path)
        except (AttributeError, OSError, ValueError, c.ArgumentError):
            v = ()
        if not v:
            raise UnverifiedProgram('副本已保存，无法读取 Illustrator 版本。')
        if v[:1] != (31,):
            raise ValueError('副本已保存，请使用 Illustrator 31.x。')
        try:
            signer = verified_signer(path, handle)
        except TrustFailure as ex:
            raise UnverifiedProgram('副本已保存，Illustrator '+str(ex)) from ex
        except (AttributeError, OSError, ValueError, c.ArgumentError) as ex:
            raise UnverifiedProgram('副本已保存，Windows 签名验证服务不可用。') from ex
        if not signer or signer not in ADOBE_ORGANIZATIONS:
            raise UnverifiedProgram(VERIFY_ERROR)
        yield v


def local_program(path):
    """Expand short install paths before checking and launching that exact local file."""
    if not path.is_absolute() or path.name.lower() != 'illustrator.exe':
        raise UnverifiedProgram(PATH_ERROR)
    if os.name == 'nt' and (len(path.drive) != 2 or path.drive[1:] != ':'):
        raise UnverifiedProgram(PATH_ERROR)
    try:
        actual = path.resolve(strict=True)
    except (OSError, ValueError, RuntimeError) as ex:
        raise UnverifiedProgram(PATH_ERROR) from ex
    if actual.name.lower() != 'illustrator.exe' or (os.name == 'nt' and len(actual.drive) != 2):
        raise UnverifiedProgram(PATH_ERROR)
    return actual

def exe_in(command):
    m=re.match(r'(?i)^\s*"?(.+?[\\/]illustrator\.exe)(?:"|,|\s|$)',str(command))
    return os.path.expandvars(m[1]) if m else None

def running():
    k=c.WinDLL('kernel32',use_last_error=True)
    k.K32EnumProcesses.argtypes=[c.POINTER(w.DWORD),w.DWORD,c.POINTER(w.DWORD)]
    k.OpenProcess.argtypes=[w.DWORD,w.BOOL,w.DWORD];k.OpenProcess.restype=w.HANDLE
    k.QueryFullProcessImageNameW.argtypes=[w.HANDLE,w.DWORD,w.LPWSTR,c.POINTER(w.DWORD)]
    k.CloseHandle.argtypes=[w.HANDLE]
    pids=(w.DWORD*8192)();n=w.DWORD()
    if not k.K32EnumProcesses(pids,c.sizeof(pids),c.byref(n)):return
    buf=c.create_unicode_buffer(4096)
    for pid in pids[:n.value//c.sizeof(w.DWORD)]:
        if not pid:continue
        h=k.OpenProcess(0x1000,False,pid)
        if not h:continue
        try:
            ln=w.DWORD(len(buf))
            if k.QueryFullProcessImageNameW(h,0,buf,c.byref(ln)) and buf.value.lower().endswith('\\illustrator.exe'):
                yield buf.value
        finally:k.CloseHandle(h)

def version(path):
    dll=c.WinDLL('version.dll',winmode=0x800)
    dll.GetFileVersionInfoSizeW.argtypes=[w.LPCWSTR,c.POINTER(w.DWORD)]
    dll.GetFileVersionInfoW.argtypes=[w.LPCWSTR,w.DWORD,w.DWORD,c.c_void_p]
    dll.VerQueryValueW.argtypes=[c.c_void_p,w.LPCWSTR,c.POINTER(c.c_void_p),c.POINTER(w.UINT)]
    n=dll.GetFileVersionInfoSizeW(str(path),None)
    if not 0<n<16777216:return ()
    data=c.create_string_buffer(n);ptr=c.c_void_p();ln=w.UINT()
    if not dll.GetFileVersionInfoW(str(path),0,n,data):return ()
    if not dll.VerQueryValueW(data,'\\',c.byref(ptr),c.byref(ln)) or ln.value<24:return ()
    v=c.cast(ptr,c.POINTER(w.DWORD))
    if v[0]!=0xFEEF04BD:return ()
    def pair(i):return (v[i]>>16,v[i]&65535,v[i+1]>>16,v[i+1]&65535)
    vals=[pair(2),pair(4)]
    return next((v for v in vals if v[0]==31),vals[0])

def registered():
    import winreg
    def get(root,key,which=None):
        try:
            with winreg.OpenKey(root,key,0,winreg.KEY_READ|winreg.KEY_WOW64_64KEY) as h:
                return winreg.QueryValueEx(h,which)[0]
        except OSError:return ''
    for root in (winreg.HKEY_LOCAL_MACHINE,winreg.HKEY_CURRENT_USER):
        yield get(root,r'SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\Illustrator.exe')
    for v in ('Illustrator.Application.31','Illustrator.Application'):
        cls=get(winreg.HKEY_CLASSES_ROOT,v+r'\CLSID')
        if re.fullmatch(r'\{[a-fA-F0-9\-]{36}\}',cls):
            yield get(winreg.HKEY_CLASSES_ROOT,'CLSID\\'+cls+r'\LocalServer32')
    root=winreg.HKEY_LOCAL_MACHINE
    key=r'SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall'
    try:
        with winreg.OpenKey(root,key,0,winreg.KEY_READ|winreg.KEY_WOW64_64KEY) as h:
            for i in range(winreg.QueryInfoKey(h)[0]):
                record=key+'\\'+winreg.EnumKey(h,i)
                if 'illustrator' not in str(get(root,record,'DisplayName')).lower():continue
                yield get(root,record,'DisplayIcon')
                base=get(root,record,'InstallLocation')
                if base:
                    for p in standard_paths(Path(base)):yield str(p)
    except OSError:pass

def standard_paths(base):
    yield base/'Support Files'/'Contents'/'Windows'/'Illustrator.exe'
    yield base/'Illustrator.exe'

def standard():
    paths={Path(os.environ[x]) for x in ('ProgramFiles','ProgramW6432') if os.environ.get(x)}
    for root in paths:
        for d in (root/'Adobe').glob('*Illustrator*'):
            for p in standard_paths(d):yield str(p)

def choice():
    # Native dialog is used only for a custom installation that is not registered.
    class OPEN(c.Structure):
        _fields_=[('lStructSize',w.DWORD),('hwndOwner',w.HWND),('hInstance',w.HINSTANCE),
        ('lpstrFilter',w.LPCWSTR),('lpstrCustomFilter',w.LPWSTR),('nMaxCustFilter',w.DWORD),
        ('nFilterIndex',w.DWORD),('lpstrFile',w.LPWSTR),('nMaxFile',w.DWORD),('lpstrFileTitle',w.LPWSTR),
        ('nMaxFileTitle',w.DWORD),('lpstrInitialDir',w.LPCWSTR),('lpstrTitle',w.LPCWSTR),('Flags',w.DWORD),
        ('nFileOffset',w.WORD),('nFileExtension',w.WORD),('lpstrDefExt',w.LPCWSTR),('lCustData',w.LPARAM),
        ('lpfnHook',c.c_void_p),('lpTemplateName',w.LPCWSTR),('pvReserved',c.c_void_p),('dwReserved',w.DWORD),('FlagsEx',w.DWORD)]
    d=OPEN();d.lStructSize=c.sizeof(d);buf=c.create_unicode_buffer(32768)
    d.hwndOwner=int(os.environ.get('VT_WINDOW') or '0')
    d.lpstrFile=c.cast(buf,w.LPWSTR);d.nMaxFile=len(buf);d.nFilterIndex=1
    d.lpstrFilter='Adobe Illustrator 31.x\0Illustrator.exe\0\0'
    d.lpstrTitle='请选择 Illustrator 31 的 Illustrator.exe，取消可保留导出文件'
    d.lpstrInitialDir=str(Path(os.environ['ProgramFiles'])/'Adobe')
    d.Flags=0x80000|0x1000|0x800|8
    if c.WinDLL('comdlg32').GetOpenFileNameW(c.byref(d)):return buf.value

def rank(v,active):
    return (v[:3]==(31,0,1),active,v)

def detect():
    if os.name!='nt':return None
    return find_installation()

def find_installation():
    opts=[];seen=set();failure=None;inaccessible=False
    for source in (running,registered,standard):
        try:
            for cmd in source():
                path=exe_in(cmd)
                if not path:continue
                try:
                    p=local_program(Path(path))
                    if p in seen:continue
                    seen.add(p)
                    with checked_program(p) as v:
                        opts.append((rank(v,source==running),p))
                except UnverifiedProgram as ex:
                    if str(ex)==PATH_ERROR:
                        if isinstance(ex.__cause__, PermissionError):inaccessible=True
                    elif failure is None:
                        failure=str(ex)
                    continue
                except (ValueError,OSError):
                    continue
        except (AttributeError,ValueError,TypeError,OSError):continue
    if opts:return max(opts,key=lambda z:z[0])[1]
    if failure:raise UnverifiedProgram(failure)
    loc=choice()
    if loc:
        p=local_program(Path(loc))
        with checked_program(p):return p
    if inaccessible:raise UnverifiedProgram(PATH_ERROR)
    return None

def launch(exe,target,source,invoke=subprocess.Popen,extras=()):
    # Path arguments only. Never feed a command string to a shell.
    if not exe or exe.name.lower()!='illustrator.exe' or not exe.is_absolute():raise ValueError('找不到 Illustrator 31.x')
    if not target.is_file() or target.suffix.lower() not in ('.pdf','.svg') or target.samefile(source):raise ValueError('需要单独的 PDF 或 SVG 副本')
    if any(not f.is_file() or f.suffix.lower()!='.svg' or f.samefile(source) for f in extras):
        raise ValueError('需要独立的 SVG 文件。')
    args=[str(exe),str(target.resolve()),*(str(f.resolve()) for f in extras)]
    if len(subprocess.list2cmdline(args))>31200:raise ValueError('图稿文件较多，请从文件夹打开。')
    # A batch may outlive the original selection. Revalidate each time, holding
    # the checked file open until Windows has created the process.
    with checked_program(exe):
        proc=invoke(args,shell=False,close_fds=True,cwd=str(exe.parent),
                    stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    try:
        rc=proc.wait(timeout=0.65)
    except subprocess.TimeoutExpired:return
    if rc:raise OSError('Illustrator 未接受打开请求')
