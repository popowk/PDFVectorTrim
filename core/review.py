"""Build an opt-in, self-contained visual comparison of the two verified files."""
from pathlib import Path
import base64
import json
import os
import struct
import tempfile
import zlib

import engine
from probe import classify

def png(data,w,h):
    # Serialize PDFium's packed BGR raster as a standard RGB PNG.
    def chunk(tag,b):
        return struct.pack('>I',len(b))+tag+b+struct.pack('>I',zlib.crc32(tag+b)&0xffffffff)
    if len(data)!=w*h*3:raise ValueError('图像数据长度异常。')
    rgb=bytearray(len(data))
    rgb[0::3]=data[2::3];rgb[1::3]=data[1::3];rgb[2::3]=data[0::3]
    rows=b''.join(b'\0'+rgb[i:i+w*3] for i in range(0,len(rgb),w*3))
    buf=(b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>IIBBBBB',w,h,8,2,0,0,0))
        +chunk(b'IDAT',zlib.compress(rows,3))+chunk(b'IEND',b''))
    return base64.b64encode(buf).decode('ascii')

def read(path,key):
    if not path.is_file() or path.suffix.lower()!='.pdf' or path.stat().st_size>engine.MAXFILE:
        raise ValueError('找不到此次处理使用的 PDF。')
    data=path.read_bytes()
    if engine.sha(data)!=key:raise ValueError('原稿或副本已变化。请重新处理后生成对比页。')
    return data

def report(original,target,source_hash,target_hash):
    src=Path(original).resolve();out=Path(target).resolve()
    if src==out:raise ValueError('需要两个独立文件。')
    a=read(src,source_hash);b=read(out,target_hash)
    before=engine.external_proof(a)
    after=before if a==b else engine.proof(b,True)
    old,first=before;new,last=after
    if len(old)!=len(new):raise ValueError('原文件和副本的页数不同。')
    pages=[];offset=0
    for m,n in zip(old,new):
        if m[:6]!=n[:6] or m[-2]!=n[-2]:raise ValueError('页面信息已变化，请重新处理。')
        end=offset+m[-2];left=first[offset:end];right=last[offset:end];offset=end
        w,h=m[4:6]
        delta=0 if left==right else sum(abs(i-j) for i,j in zip(left,right))
        pages.append(dict(w=w,h=h,kind=classify([m[6]]),fig=m[6][4],a=m[-1],b=n[-1],
                         mae=round(delta/len(left),6),orig=png(left,w,h),copy=None if left==right else png(right,w,h)))
    payload=json.dumps(dict(name=src.name,target=out.name,before=len(a),after=len(b),pages=pages),
                       ensure_ascii=True,separators=(',',':')).replace('<',r'\u003c').replace('>',r'\u003e').replace('&',r'\u0026')
    template=Path(__file__).with_name('review.html').read_text(encoding='utf-8')
    if template.count('@@DATA@@')!=1:raise ValueError('无法加载预览模板。')
    content=template.replace('@@DATA@@',payload).encode('utf-8')
    fh=tempfile.NamedTemporaryFile(dir=out.parent,prefix='.vt-report-',suffix='.part',delete=False)
    tmp=Path(fh.name)
    try:
        with fh:
            fh.write(content);fh.flush();os.fsync(fh.fileno())
        for i in range(1,500):
            dest=out.with_name(out.stem[:112]+'-compare'+('' if i==1 else f'-{i}')+'.html')
            if not engine.clean(dest):continue
            try:
                engine.atomic_new(tmp,dest)
                return dest
            except (FileExistsError,IsADirectoryError):continue
        raise ValueError('同名的对比页过多。')
    finally:tmp.unlink(missing_ok=True)
