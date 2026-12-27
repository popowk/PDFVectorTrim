"""Offline release validation for the build pipeline only. Never shipped in the desktop app."""
from pathlib import Path
import hashlib
import os
import re
import stat
import struct
import zipfile
import zlib

CURRENT=(Path(__file__).resolve().parents[1]/'VERSION').read_text(encoding='ascii').strip()
REPO='popowk/PDFVectorTrim'
EXE='PDFVectorTrim.exe'
ARCHIVE='PDFVectorTrim-Windows-x64.zip'
MAX_SIZE=128*1024*1024
CLIENT_SCRIPTS=('artwork.py','diagnostics.py','drawingml.py','engine.py','exports.py',
                'illustrator.py','markers.py','probe.py','resources.py','review.py','run.py','vectors.py')

class PackageError(ValueError):
    pass

def require(ok,why='发布信息不完整。'):
    if not ok:raise PackageError(why)

def number(text):
    require(isinstance(text,str) and re.fullmatch(r'(?:0|[1-9][0-9]{0,4})(?:\.(?:0|[1-9][0-9]{0,4})){2}',text),'只接受正式版本号。')
    t=tuple(map(int,text.split('.')))
    require(max(t)<=65535)
    return t

def published_asset(doc,expected):
    """Check the one stable tag being published. No client-side version negotiation."""
    require(isinstance(doc,dict) and doc.get('draft') is False and doc.get('prerelease') is False)
    require(doc.get('tag_name')==expected=='v'+CURRENT and number(CURRENT)!=(0,0,0),'Unexpected package version')
    assets=doc.get('assets')
    require(isinstance(assets,list))
    matches=[a for a in assets if isinstance(a,dict) and a.get('name')==ARCHIVE]
    require(len(matches)==1 and matches[0].get('state')=='uploaded','正式版缺少唯一的 Windows ZIP 包。')
    asset=matches[0]
    url=f'https://github.com/{REPO}/releases/download/{expected}/{ARCHIVE}'
    require(asset.get('browser_download_url')==url,'下载地址与指定仓库不符。')
    sha=asset.get('digest');size=asset.get('size')
    require(isinstance(sha,str) and re.fullmatch(r'sha256:[0-9a-f]{64}',sha),'GitHub 未提供有效的 SHA-256，已停止发布。')
    require(type(size) is int and 65536<=size<=MAX_SIZE,'发布文件大小异常。')
    return size,sha[7:]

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

def read_package(stream,version):
    """Only the exact root-level regular EXE is permitted. No ZIP path is ever extracted."""
    why='ZIP 内容异常。'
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
        raise PackageError(why) from e
    inspect_pe(data,version)
    return data

def verify_package(folder,digest,size=None):
    """Use the same checked ZIP and binary bytes for staging, publishing and review."""
    package=Path(folder)/ARCHIVE
    with package.open('rb') as stream:
        length=os.fstat(stream.fileno()).st_size
        if (not 22<=length<=MAX_SIZE or (size is not None and length!=size)
                or hashlib.file_digest(stream,'sha256').hexdigest()!=digest):
            raise ValueError('ZIP digest or size mismatch')
        binary=read_package(stream,CURRENT)
    sums=(Path(folder)/'SHA256SUMS.txt').read_text(encoding='ascii').splitlines()
    if sums!=[digest+'  '+ARCHIVE,sha(binary)+'  '+EXE]:
        raise ValueError('Release checksums do not match')
    return binary
