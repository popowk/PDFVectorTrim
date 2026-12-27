"""Offline release validation for the build pipeline only. Never shipped in the desktop app."""
from pathlib import Path
import hashlib
import os
import re
import stat
import struct
import zipfile
import zlib

ROOT=Path(__file__).resolve().parents[1]
CURRENT=(ROOT/'VERSION').read_text(encoding='ascii').strip()
REPO='popowk/PDFVectorTrim'
EXE='PDFVectorTrim.exe'
ARCHIVE='PDFVectorTrim-Windows-x64.zip'
CHECKSUMS='SHA256SUMS.txt'
MAX_SIZE=128*1024*1024
CLIENT_SCRIPTS=('artwork.py','diagnostics.py','drawingml.py','engine.py','exports.py',
                'illustrator.py','markers.py','probe.py','publisher.py','resources.py','review.py','run.py','vectors.py')

# Reviewed independently of the runner producing the EXE. The upstream fixture
# test recomputes this list directly from the archives pinned in runtime.lock.json.
DEPENDENCY_COUNT=235
DEPENDENCY_INDEX='8cce8836259e0ea757fabe7c80f088fdeaae1c0ed85d234e14bf198faa9c73b5'
# The ZIP creator OS in an empty PowerPoint template differs across build hosts.
TEMPLATE_DIGESTS={
    '5d783d6684e32ea0f103429000e15a751c61b6df946b9b4b49bab82aaa2c70cd', # Windows
    'fbf7cbe41b10ecad37b518982cbd1eed70e2513a5e5e4c2a9426d9640f7bfe26', # POSIX
}

class PackageError(ValueError):
    pass

def require(ok,why='发布信息不完整。'):
    if not ok:raise PackageError(why)

def number(text):
    require(isinstance(text,str) and re.fullmatch(r'(?:0|[1-9][0-9]{0,4})(?:\.(?:0|[1-9][0-9]{0,4})){2}',text),'只接受正式版本号。')
    t=tuple(map(int,text.split('.')))
    require(max(t)<=65535)
    return t

def published_assets(doc,expected):
    """Only the two declared attachments may be on the verified release."""
    require(isinstance(doc,dict) and doc.get('draft') is False and doc.get('prerelease') is False)
    require(doc.get('tag_name')==expected=='v'+CURRENT and number(CURRENT)!=(0,0,0),'Unexpected package version')
    assets=doc.get('assets')
    limits={ARCHIVE:(65536,MAX_SIZE), CHECKSUMS:(1,512)}
    require(isinstance(assets,list) and len(assets)==len(limits),'正式版附件数量异常。')
    verified={}
    for asset in assets:
        require(isinstance(asset,dict) and asset.get('state')=='uploaded','发布附件未就绪。')
        name=asset.get('name')
        require(isinstance(name,str) and name in limits and name not in verified,'附件重复或未经声明。')
        url=f'https://github.com/{REPO}/releases/download/{expected}/{name}'
        require(asset.get('browser_download_url')==url,'下载地址与指定仓库不符。')
        digest=asset.get('digest');size=asset.get('size')
        require(isinstance(digest,str) and re.fullmatch(r'sha256:[0-9a-f]{64}',digest),'GitHub 未提供有效的 SHA-256。')
        low,high=limits[name]
        require(type(size) is int and low<=size<=high,'发布文件大小异常。')
        verified[name]=(size,digest[7:])
    return verified

def sha(data):
    return hashlib.sha256(data).hexdigest()

def dependency_index(digests):
    rows = (f'{digest}  {name}\n' for name, digest in sorted(digests.items()))
    return sha(''.join(rows).encode('ascii'))

def verify_runtime(block):
    """Check every packaged member against inputs outside the build artifact."""
    block = memoryview(block)
    require(len(block) >= 8 and block[:4] == b'VTB1', '缺少内置组件清单。')
    count, = struct.unpack_from('<I', block, 4)
    sources = {name: ROOT/'core'/name for name in (*CLIENT_SCRIPTS, 'review.html')}
    sources['VTracer-LICENSE.txt'] = ROOT/'docs'/'VTracer-LICENSE.txt'
    require(count == DEPENDENCY_COUNT + len(sources) + 1, '内置组件数量异常。')
    pos = 8
    seen = set()
    dependencies = {}
    for _ in range(count):
        require(pos + 8 <= len(block), '内置组件记录不完整。')
        size, length = struct.unpack_from('<II', block, pos)
        pos += 8
        require(0 < size <= 127 and pos + size + length <= len(block), '内置组件长度异常。')
        raw_name = bytes(block[pos:pos + size])
        require(re.fullmatch(rb'[A-Za-z0-9._+/-]+', raw_name), '内置组件名称异常。')
        name = raw_name.decode('ascii')
        require(name.lower() not in seen and not {'', '.', '..'}.intersection(name.split('/')),
                '内置组件重复或路径异常。')
        seen.add(name.lower())
        pos += size
        body = block[pos:pos + length]
        pos += length
        if name in sources:
            expected = sources.pop(name).read_bytes().replace(b'\r\n', b'\n')
            require(body == expected or body == expected.replace(b'\n', b'\r\n'),
                    '内置文件与发布源码不一致：' + name)
        elif name == 'blank.pptx':
            require(sha(body) in TEMPLATE_DIGESTS, '空白演示文稿模板未通过校验。')
        else:
            dependencies[name] = sha(body)
    require(pos == len(block) and not sources and 'blank.pptx' in seen, '内置组件清单不完整。')
    require(len(dependencies) == DEPENDENCY_COUNT and dependency_index(dependencies) == DEPENDENCY_INDEX,
            '运行依赖与已核对的发布清单不一致。')
    return count

def inspect_pe(buf,version):
    """Read version and runtime resources from the actual EXE without loading it."""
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
        require(0<=offset<=length-16,why)
        n=sum(read('HH',base+offset+12))
        require(0<n<256 and offset+16+n*8<=length,why)
        entries=dict(read('II',base+offset+16+i*8) for i in range(n))
        require(len(entries)==n,why)
        return entries
    def resource(kind,ident):
        node=0
        for key in (kind,ident):
            entries=table(node)
            if node:
                require(len(entries)==1,why)
            ptr=entries.get(key,0)
            require(ptr&0x80000000,why)
            node=ptr&0x7fffffff
        languages=table(node)
        require(len(languages)==1,why)
        leaf=next(iter(languages.values()))
        require(leaf<=length-16,why)
        off,n=read('II',base+leaf)
        require(n>0 and rva<=off and off-rva+n<=length,why)
        return memoryview(buf)[base+off-rva:base+off-rva+n]
    raw=resource(16,1)
    require(len(raw)<65536,why)
    info=bytes(raw)
    a,b,c=number(version)
    require(struct.pack('<6I',0xFEEF04BD,65536,(a<<16)|b,c<<16,(a<<16)|b,c<<16) in info,why)
    for key,value in [('OriginalFilename',EXE),('ProductName','PDFVectorTrim'),('ProductVersion',version)]:
        field=(key+'\0').encode('utf-16-le')
        ix=info.find(field);require(ix>=0,why)
        start=(ix+len(field)+3)&~3
        require(info.startswith((value+'\0').encode('utf-16-le'),start),why)
    return verify_runtime(resource(10,320))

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

def verify_package(folder,digest,size=None,*,manifest=None):
    """Use the same checked ZIP and binary bytes for staging, publishing and review."""
    package=Path(folder)/ARCHIVE
    with package.open('rb') as stream:
        length=os.fstat(stream.fileno()).st_size
        if (not 22<=length<=MAX_SIZE or (size is not None and length!=size)
                or hashlib.file_digest(stream,'sha256').hexdigest()!=digest):
            raise ValueError('ZIP digest or size mismatch')
        binary=read_package(stream,CURRENT)
    with (Path(folder)/CHECKSUMS).open('rb') as stream:
        raw=stream.read(513)
    if manifest is not None and (len(raw),sha(raw))!=manifest:
        raise ValueError('Published checksum file digest or size mismatch')
    expected=f'{digest}  {ARCHIVE}\n{sha(binary)}  {EXE}\n'.encode('ascii')
    if raw not in (expected,expected.replace(b'\n',b'\r\n')):
        raise ValueError('Release checksums do not match')
    return binary
