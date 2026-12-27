"""Manual check. A user-requested installation replaces only the calling EXE.
The only trust source is the public repository on GitHub over verified HTTPS.
"""
from __future__ import annotations
from dataclasses import dataclass
from pathlib import Path
import ctypes
from ctypes import wintypes
import hashlib
import json
import os
import re
import ssl
import stat
import struct
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile
import zlib

ROOT=Path(__file__).resolve().parent
# The embedded interpreter runs isolated. Import only from its verified runtime.
if __name__=="__main__":sys.path.insert(0,str(ROOT))
import winsafety
CURRENT=((ROOT/'VERSION') if (ROOT/'VERSION').is_file() else ROOT.parent/'VERSION').read_text(encoding='ascii').strip()
REPO='popowk/PDFVectorTrim'
API=f'https://api.github.com/repos/{REPO}/releases/latest'
EXE='PDFVectorTrim.exe'
ARCHIVE='PDFVectorTrim-Windows-x64.zip'
MAX_SIZE=128*1024*1024
CDN={'release-assets.githubusercontent.com','objects.githubusercontent.com','github-releases.githubusercontent.com'}

class UpdateError(Exception):
    pass

def require(ok,why='更新信息不完整，已停止。'):
    if not ok:raise UpdateError(why)

def number(text):
    require(isinstance(text,str) and re.fullmatch(r'(?:0|[1-9][0-9]{0,4})(?:\.(?:0|[1-9][0-9]{0,4})){2}',text),'只接受正式版本号。')
    t=tuple(map(int,text.split('.')))
    require(max(t)<=65535)
    return t

@dataclass(frozen=True)
class Release:
    version:str
    url:str
    size:int
    sha:str

def parse(doc,local=CURRENT):
    require(isinstance(doc,dict) and doc.get('draft') is False and doc.get('prerelease') is False)
    tag=doc.get('tag_name')
    require(isinstance(tag,str) and tag.startswith('v'))
    v=tag[1:]
    if number(v)<=number(local):return None
    assets=doc.get('assets')
    require(isinstance(assets,list))
    matches=[a for a in assets if isinstance(a,dict) and a.get('name')==ARCHIVE]
    require(len(matches)==1 and matches[0].get('state')=='uploaded','正式版缺少唯一的 Windows ZIP 包。')
    asset=matches[0]
    url=f'https://github.com/{REPO}/releases/download/{tag}/{ARCHIVE}'
    require(asset.get('browser_download_url')==url,'下载地址与指定仓库不符。')
    sha=asset.get('digest');size=asset.get('size')
    require(isinstance(sha,str) and re.fullmatch(r'sha256:[0-9a-f]{64}',sha),'GitHub 未提供有效的 SHA-256，已停止更新。')
    require(type(size) is int and 65536<=size<=MAX_SIZE,'更新文件大小异常。')
    return Release(v,url,size,sha[7:])

class SafeRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        u=urllib.parse.urlsplit(newurl)
        require(req.full_url!=API and u.scheme=='https' and u.netloc in CDN,'已拒绝未知的下载跳转。')
        return super().redirect_request(req,fp,code,msg,headers,newurl)

def request(url):
    headers={'User-Agent':'PDFVectorTrim/'+CURRENT,'Accept':'application/vnd.github+json' if url==API else 'application/octet-stream'}
    ctx=ssl.create_default_context()
    ctx.minimum_version=ssl.TLSVersion.TLSv1_2
    client=urllib.request.build_opener(SafeRedirect(),urllib.request.HTTPSHandler(context=ctx))
    return client.open(urllib.request.Request(url,headers=headers),timeout=18)

def latest(fetch=request):
    try:
        with fetch(API) as r:
            raw=r.read(1048577)
            require(len(raw)<=1048576)
            return parse(json.loads(raw))
    except urllib.error.HTTPError as e:
        if e.code==404:raise UpdateError('暂时没有可读取的正式版本。') from e
        if e.code in (403,429):raise UpdateError('GitHub 暂时限制访问，请稍后再试。') from e
        raise

def sha(data):
    return hashlib.sha256(data).hexdigest()

def inspect_pe(buf,version):
    """Read only the version resource of the expected x64 GUI binary, without loading code."""
    why='文件类型、程序名称或版本与发布信息不匹配。'
    require(65536<=len(buf)<=MAX_SIZE and buf[:2]==b'MZ',why)
    def read(fmt,p):
        require(p>=0 and p+struct.calcsize('<'+fmt)<=len(buf),why)
        return struct.unpack_from('<'+fmt,buf,p)
    pe,=read('I',60)
    require(buf[pe:pe+4]==b'PE\0\0',why)
    machine,count,_,_,_,size,_=read('HHIIIHH',pe+4)
    require(machine==0x8664 and 0<count<=64 and read('H',pe+24)[0]==0x20b and read('H',pe+92)[0]==2,why)
    sections=[read('8sIIII',pe+24+size+i*40) for i in range(count)]
    match=[s for s in sections if s[0].rstrip(b'\0')==b'.rsrc']
    require(len(match)==1,why)
    _,_,rva,length,base=match[0]
    require(0<base<base+length<=len(buf),why)
    def table(offset):
        n=sum(read('HH',base+offset+12))
        require(0<n<256 and offset+16+n*8<=length,why)
        return dict(read('II',base+offset+16+i*8) for i in range(n))
    node=0
    for k in (16,1):
        ptr=table(node).get(k,0)
        require(ptr&0x80000000,why)
        node=ptr&0x7fffffff
    leaf=next(iter(table(node).values()))
    off,n=read('II',base+leaf)
    require(0<n<65536 and rva<=off and off-rva+n<=length,why)
    info=buf[base+off-rva:base+off-rva+n]
    a,b,c=number(version)
    require(struct.pack('<6I',0xFEEF04BD,65536,(a<<16)|b,c<<16,(a<<16)|b,c<<16) in info,why)
    for key,value in [('OriginalFilename',EXE),('ProductName','PDFVectorTrim'),('ProductVersion',version)]:
        field=(key+'\0').encode('utf-16-le')
        ix=info.find(field);require(ix>=0,why)
        start=(ix+len(field)+3)&~3
        require(info.startswith((value+'\0').encode('utf-16-le'),start),why)

def progress(key,msg):
    sys.stdout.buffer.write((key+'\t'+str(msg).replace('\n',' ')+'\n').encode('utf-8'))
    sys.stdout.buffer.flush()

def read_package(stream,version):
    """Only the exact root-level regular EXE is permitted. No ZIP path is ever extracted."""
    why='ZIP 内容异常，请重新下载官方压缩包。'
    try:
        stream.seek(0,os.SEEK_END)
        length=stream.tell()
        require(22<=length<=MAX_SIZE,why)
        # A single standard ZIP entry, no multi-disk archives, ZIP64, comments or overlays.
        # Bound the central directory before zipfile can allocate per-entry structures.
        stream.seek(-22,os.SEEK_END)
        sig,disk,start,count,total,size,offset,comment=struct.unpack('<4s4H2IH',stream.read(22))
        require(sig==b'PK\x05\x06' and disk==start==comment==0 and count==total==1
                and 46<=size<=4096 and offset+size+22==length,why)
        with zipfile.ZipFile(stream,'r') as package:
            entries=package.infolist()
            require(len(entries)==1,why)
            item=entries[0]
            require(item.filename==item.orig_filename==EXE and item.header_offset==0
                    and not (item.external_attr & 0x10) and not (item.flag_bits & 1)
                    and stat.S_IFMT(item.external_attr>>16) in (0,stat.S_IFREG)
                    and item.compress_type in (zipfile.ZIP_STORED,zipfile.ZIP_DEFLATED)
                    and 65536<=item.file_size<=MAX_SIZE and 0<item.compress_size<=length,why)
            with package.open(item,'r') as payload:
                data=payload.read(MAX_SIZE+1)
            require(len(data)==item.file_size,why)
    except (zipfile.BadZipFile,zipfile.LargeZipFile,NotImplementedError,EOFError,
            RuntimeError,ValueError,struct.error,zlib.error,OverflowError) as e:
        raise UpdateError(why) from e
    inspect_pe(data,version)
    return data

def download(release,target,fetch=request,report=progress):
    """Verify GitHub's digest before unpacking. Pin the extracted EXE separately for swap()."""
    require(number(release.version)>number(CURRENT))
    require(release.url==f'https://github.com/{REPO}/releases/download/v{release.version}/{ARCHIVE}')
    require(65536<=release.size<=MAX_SIZE)
    deadline=time.monotonic()+240
    with tempfile.TemporaryFile(dir=target.parent,prefix='.PDFVectorTrim-',suffix='.zip.part') as archive:
        with fetch(release.url) as src:
            total=0;last=-1
            while True:
                block=src.read(256*1024)
                if not block:break
                total+=len(block)
                require(total<=release.size and time.monotonic()<=deadline,'下载超时或文件过大。')
                archive.write(block)
                pct=100*total//release.size
                if pct!=last:report('t',f'正在下载 ZIP  {pct}%');last=pct
        require(total==release.size,'更新包下载不完整。')
        report('t','正在校验 ZIP 完整性')
        archive.seek(0)
        require(hashlib.file_digest(archive,'sha256').hexdigest()==release.sha,'ZIP 的 SHA-256 不一致，已取消更新。')
        report('t','正在解压并核对程序版本')
        data=read_package(archive,release.version)
    exe_sha=sha(data)
    out=tempfile.NamedTemporaryFile(dir=target.parent,prefix='.PDFVectorTrim-',suffix='.exe',delete=False)
    tmp=Path(out.name)
    identity=None
    try:
        with out:
            identity=os.fstat(out.fileno())
            out.write(data)
            out.flush();os.fsync(out.fileno())
        checked_bytes(tmp,exe_sha,identity)
        return tmp,exe_sha
    except BaseException:
        cleanup_owned(tmp,identity)
        raise

def local_executable(name):
    """Resolve Windows 8.3 aliases, without following application or directory links."""
    # QueryFullProcessImageName may preserve a short profile name such as RUNNER~1.
    # Only accept ordinary local drive paths, including their extended-length spelling.
    if name.startswith('\\\\?\\') and re.match(r'^[A-Za-z]:\\',name[4:]):
        name=name[4:]
    raw=Path(name)
    require(raw.is_absolute() and re.fullmatch(r'[A-Za-z]:',raw.drive)
            and raw.suffix.lower()=='.exe' and ':' not in name[2:],
            '请将程序解压到本地磁盘后再更新。')
    for entry in (raw,*raw.parents):
        require(not entry.is_symlink() and not entry.is_junction(),
                '程序路径包含符号链接或目录联接，请从实际目录运行。')
    target=raw.resolve(strict=True)
    require(target.drive.lower()==raw.drive.lower() and target.suffix.lower()=='.exe'
            and target.is_file() and target.samefile(raw) and not target.is_symlink(),
            '无法确认程序所在的本地路径。')
    require(target.stat().st_size<=MAX_SIZE,'当前程序大小异常。')
    return target

def parent():
    """No caller-provided target path. Keep the real parent handle throughout the handoff."""
    require(os.name=='nt')
    k=ctypes.WinDLL('kernel32',use_last_error=True)
    k.OpenProcess.argtypes=[wintypes.DWORD,wintypes.BOOL,wintypes.DWORD];k.OpenProcess.restype=wintypes.HANDLE
    k.QueryFullProcessImageNameW.argtypes=[wintypes.HANDLE,wintypes.DWORD,wintypes.LPWSTR,ctypes.POINTER(wintypes.DWORD)]
    k.WaitForSingleObject.argtypes=[wintypes.HANDLE,wintypes.DWORD];k.WaitForSingleObject.restype=wintypes.DWORD
    k.CloseHandle.argtypes=[wintypes.HANDLE]
    h=k.OpenProcess(0x100000|0x1000,False,os.getppid())
    require(h,'无法确认当前程序。')
    path=ctypes.create_unicode_buffer(32768);length=wintypes.DWORD(len(path))
    try:
        require(k.QueryFullProcessImageNameW(h,0,path,ctypes.byref(length)))
        target=local_executable(path.value)
        inspect_pe(checked_bytes(target),CURRENT)
    except BaseException:
        k.CloseHandle(h)
        raise
    def wait():
        return k.WaitForSingleObject(h,20000)==0
    wait.close=lambda:k.CloseHandle(h)
    return target,wait

def self_test(path):
    try:
        result=subprocess.run([str(path),'--self-test'],cwd=path.parent,timeout=60,check=False,
            stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        require(result.returncode==0,'新版启动自检失败，已停止更新。')
    except (OSError,subprocess.TimeoutExpired) as e:
        raise UpdateError('无法完成新版启动自检。') from e

def restart(target):
    p=subprocess.Popen([str(target)],cwd=target.parent,stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,close_fds=True)
    try:p.wait(timeout=1.5)
    except subprocess.TimeoutExpired:return
    raise UpdateError('应用提前退出。')

def backup_original(target,old):
    with tempfile.NamedTemporaryFile(dir=target.parent,prefix=target.stem+'-v'+CURRENT+'-',suffix='.bak',delete=False) as f:
        backup=Path(f.name)
        identity=os.fstat(f.fileno())
        f.write(old);f.flush();os.fsync(f.fileno())
    checked_bytes(backup,sha(old),identity)
    return backup

def regular_file(path):
    info=path.lstat()
    require(stat.S_ISREG(info.st_mode) and info.st_nlink==1 and
            not (getattr(info,'st_file_attributes',0)&stat.FILE_ATTRIBUTE_REPARSE_POINT)
            and info.st_size<=MAX_SIZE,'文件属性异常，已停止更新。')
    return info


def cleanup_owned(path,identity):
    if identity is None:return
    try:
        if os.path.samestat(identity,regular_file(path)):
            path.unlink()
    except (OSError,UpdateError):
        pass  # Never remove a quarantined or unexpected replacement.


def checked_bytes(path,digest=None,identity=None):
    """Recheck the file identity and content across approval, handoff and rollback."""
    try:
        before=regular_file(path)
        if identity is not None:
            require(os.path.samestat(identity,before),'文件已被替换，已停止更新。')
        with path.open('rb') as stream:
            require(os.path.samestat(before,os.fstat(stream.fileno())),'文件已变化，已停止更新。')
            data=stream.read(MAX_SIZE+1)
        require(len(data)==before.st_size and os.path.samestat(before,regular_file(path))
                and (digest is None or sha(data)==digest),'文件校验失败，已停止更新。')
        return data
    except OSError as exc:
        raise UpdateError('文件已移除或无法访问，请查看防护记录。') from exc


def swap(target,staged,backup,prior,next_sha,test=self_test,launch=restart,*,identities=None):
    require(target.parent==staged.parent==backup.parent and len({target,staged,backup})==3)
    original,candidate,saved=identities or tuple(regular_file(p) for p in (target,staged,backup))
    checked_bytes(backup,prior,saved)
    checked_bytes(staged,next_sha,candidate)
    checked_bytes(target,prior,original)
    # An access denial or sharing violation must stop the transaction immediately.
    os.replace(staged,target)
    try:
        checked_bytes(target,next_sha,candidate)
        test(target)
        checked_bytes(target,next_sha,candidate)
        launch(target)
    except Exception as exc:
        # Do not recreate a quarantined file or overwrite an unrelated replacement.
        checked_bytes(backup,prior,saved)
        checked_bytes(target,next_sha,candidate)
        os.replace(backup,target)
        checked_bytes(target,prior,saved)
        raise UpdateError('更新失败，已恢复原程序，未自动启动。') from exc


def install(release):
    target,wait=parent()
    handed=False
    staged=candidate=None
    try:
        original=regular_file(target)
        old=checked_bytes(target,identity=original)
        inspect_pe(old,CURRENT)
        prior=sha(old)
        staged,exe_sha=download(release,target)
        try:candidate=regular_file(staged)
        except OSError as exc:raise UpdateError('新版文件无法访问，已停止更新。') from exc
        data=checked_bytes(staged,exe_sha,candidate)
        try:winsafety.approve(staged,release.url,data,progress)
        except winsafety.SecurityError as exc:raise UpdateError(str(exc)) from exc
        del data
        checked_bytes(staged,exe_sha,candidate)
        progress('t','正在检查新版能否正常启动')
        self_test(staged)
        checked_bytes(staged,exe_sha,candidate)
        checked_bytes(target,prior,original)
        backup=backup_original(target,old)
        saved=regular_file(backup)
        checked_bytes(backup,prior,saved)
        progress('z','正在替换并重启')
        handed=True
        require(wait(),'旧版仍在运行，未替换文件。')
        swap(target,staged,backup,prior,exe_sha,identities=(original,candidate,saved))
    except Exception as exc:
        if not handed:raise
        msg=str(exc) if isinstance(exc,UpdateError) else '更新已停止。请检查防护记录和程序目录。'
        ctypes.WinDLL('user32').MessageBoxW(None,msg,'PDFVectorTrim',0x30)
    finally:
        close=getattr(wait,'close',None)
        if close:close()
        cleanup_owned(staged,candidate)


def main(args):
    try:
        require(args==['--check'] or (len(args)==4 and args[0]=='--apply'))
        result=latest()
        if args==['--check']:
            if result:progress('u',f'{result.version} {result.sha} {result.size}')
            else:progress('d','当前已是最新正式版')
        else:
            require(result and args[1:]==[result.version,result.sha,str(result.size)],'发布内容已变化，请重新检查更新。')
            install(result)
    except UpdateError as e:progress('e',e)
    except PermissionError:progress('e','文件被拦截或目录不可写，请检查防护记录和目录权限。')
    except (urllib.error.URLError,TimeoutError,ConnectionError):progress('e','无法连接 GitHub，请检查网络后重试。')
    except OSError as exc:
        if getattr(exc,'winerror',0) in (225,226):
            progress('e','安全软件已拦截本次更新，请查看防护记录。')
        else:progress('e','更新文件无法访问，原程序未替换。')
    except Exception:progress('e','未能校验或安装此版本，原程序未替换。')

if __name__=='__main__':main(sys.argv[1:])
