"""PDFVectorTrim • PDF in, validated new file out. No Illustrator automation."""
from __future__ import annotations
import concurrent.futures,hashlib,io,json,logging,os,subprocess,sys,tempfile,zlib
from dataclasses import dataclass
from pathlib import Path
from pypdf import PdfReader,PdfWriter
from pypdf.generic import DecodedStreamObject,DictionaryObject,NameObject as N
import pypdfium2 as pdf
import pypdfium2.raw as raw
from markers import Keep, collapse
from diagnostics import Signals
from resources import ResourcePass
from probe import classify,scan

logging.getLogger('pypdf').setLevel(logging.ERROR)
ROOT=Path(__file__).resolve().parent
MAXFILE=384*1024*1024
MAXPAGES=80
MAXDECODE=160*1024*1024

class Invalid(Exception):pass
class Mismatch(Exception):pass

@dataclass
class Result:
    output:Path
    mode:str
    original:int
    size:int
    markers:int
    nodes:int
    pages:int
    mean:float
    detail:str
    hint:str
    kind:str
    fingerprint:str
    resources:tuple

def sha(data):return hashlib.sha256(data).hexdigest()
def clean(v):
    return not v.is_symlink() and not getattr(v,'is_junction',lambda:False)()

def inspect(reader):
    if reader.is_encrypted:raise Invalid('文件已加密，请先使用可编辑的 PDF。')
    cat=reader.root_object
    if any(k in cat for k in ('/AA','/AcroForm','/Collection','/Perms','/AF')) or ('/OpenAction' in cat and isinstance(cat['/OpenAction'],dict)):
        raise Invalid('此文件含交互功能、表单、签名或附件，请用普通 PDF。')
    if '/Names' in cat and set(cat['/Names'])-{'/Dests'}:raise Invalid('文件带有附件或动作，未处理。')
    pages=list(reader.pages)
    if not 1<=len(pages)<=MAXPAGES:raise Invalid('支持 1 至 80 页的 PDF。')
    # Avoid disturbing bookmarks, layers, tags, print profiles or private application data.
    preserve=bool(set(cat)-{'/Type','/Pages','/Metadata','/Version','/PageMode','/PageLayout','/Lang'})
    for pg in pages:
        if '/AA' in pg:raise Invalid('此文件含页面动作，请用普通 PDF。')
        if pg.get('/Annots'):
            for ref in pg['/Annots']:
                an=ref.get_object()
                if an.get('/Subtype') not in ('/Link','/Text','/Highlight','/Underline') or '/AA' in an or ('/A' in an and an['/A'].get('/S') not in ('/URI','/GoTo')):
                    raise Invalid('文档含交互批注，已停止。')
            preserve=True
        if any(k in pg for k in ('/PieceInfo','/PresSteps','/StructParents','/Thumb','/VP','/Metadata')) or ('/Trans' in pg and pg['/Trans']):preserve=True
        if int(pg.get('/Rotate',0))%360 or float(pg.get('/UserUnit',1))!=1:preserve=True
        if min(float(pg.mediabox.width),float(pg.mediabox.height))<=0:raise Invalid('PDF 页面尺寸异常。')
    return pages,preserve

def proof(data,analyze=False):
    """Only call PDFium from one thread in each process."""
    meta=[];pixels=bytearray()
    with pdf.PdfDocument(data) as doc:
        count=len(doc)
        if not 1<=count<=MAXPAGES:raise Invalid('页数不在支持范围内。')
        for idx in range(count):
            page=doc[idx]
            try:
                w,h=page.get_size()
                if not 0.01<w<200000 or not .01<h<200000:raise Invalid('不支持该画板尺寸。')
                txt=page.get_textpage()
                try:
                    text=txt.get_text_bounded()
                    if '未包含 PDF 内容' in text or 'without PDF Content' in text:
                        raise Invalid('这份文档没有 PDF 图稿，请在 Illustrator 中打开原 AI 文件。')
                    th=sha(text.encode('utf-8','surrogatepass'))
                finally:txt.close()
                scale=min(2,2800/max(w,h),(min(2350000,6300000/count)/(w*h))**.5)
                bmp=page.render(scale=scale,draw_annots=False,limit_image_cache=True,force_bitmap_format=raw.FPDFBitmap_BGR)
                try:
                    buf=bytes(bmp.buffer);stride=bmp.stride;width=bmp.width*3
                    if width!=stride:buf=b''.join(buf[n*stride:n*stride+width] for n in range(bmp.height))
                    info=scan(page,text) if analyze else None
                    meta.append([round(w,4),round(h,4),page.get_rotation(),th,bmp.width,bmp.height,info,len(buf),raw.FPDFPage_CountObjects(page)])
                    pixels.extend(buf)
                finally:bmp.close()
            finally:page.close()
    return meta,bytes(pixels)

def proof_worker():
    data=sys.stdin.buffer.read(MAXFILE+1)
    if len(data)>MAXFILE:raise Invalid('输入过大。')
    m,b=proof(data,True)
    sys.stdout.buffer.write(json.dumps(m,separators=(',',':')).encode('ascii')+b'\n'+zlib.compress(b,1))

def external_proof(data):
    cp=subprocess.run([sys.executable,'-I','-B',str(ROOT/'run.py'),'--proof'],input=data,
        capture_output=True,timeout=150,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    if cp.returncode:raise Invalid('无法可靠渲染原稿，未打开任何文件。请检查 PDF。')
    head,body=cp.stdout.split(b'\n',1)
    return json.loads(head),zlib.decompress(body)

def compare(proof1,proof2,deltas):
    a,ai=proof1;b,bi=proof2
    if len(a)!=len(b) or len(a)!=len(deltas) or len(ai)!=len(bi):raise Mismatch('页数或画面大小有变化')
    start=0;peak=0.
    for x,y,delta in zip(a,b,deltas):
        if x[:6]!=y[:6] or x[-2]!=y[-2] or x[-1]-y[-1]!=delta:raise Mismatch('文字、画板或对象计数有变化')
        n=x[-2];u=ai[start:start+n];v=bi[start:start+n];start+=n
        if u==v:continue
        if not delta:raise Mismatch('页面渲染有变化')
        total=0;worst=0
        # A merged fill/stroke can differ slightly at antialiased boundaries.
        for k in range(0,n,32768):
            l=u[k:k+32768];r=v[k:k+32768]
            if l==r:continue
            vals=[abs(i-j) for i,j in zip(l,r)]
            total+=sum(vals);worst=max(worst,max(vals))
        peak=max(peak,total/n)
        if peak>.35 or worst>80:raise Mismatch('渲染差异超过容差')
    if start!=len(ai):raise Mismatch('像素核对不完整')
    return peak

def get_body(pg):
    b=pg.get_contents()
    if b is None:return b''
    val=b.get_data()
    if len(val)>MAXDECODE:raise Keep()
    return val

def rebuild(reader,pages,data,progress,signals,resources):
    layout=[];npoints=0;budget=0
    for idx,pg in enumerate(pages):
        progress(16+int(38*idx/len(pages)),f'分析第 {idx+1} 页的路径和资源')
        old=get_body(pg)
        if not old:raise Keep()
        budget+=len(old)
        if budget>MAXDECODE:raise Keep()
        body=old;hits=0;nodes=0
        has_objects='/Resources' in pg and '/XObject' in pg['/Resources']
        if has_objects:
            try:
                body,hits,nodes=collapse(reader,pg,data,old)
            except (Keep,ValueError,KeyError,OverflowError,AttributeError,TypeError,zlib.error):
                if len(pg['/Resources']['/XObject'])>3000:raise Keep('本页包含大量无法安全合并的对象，保留原结构。')
        if not hits:
            signals.page(old)
            if has_objects:resources.apply(pg,reader,old)
        else:
            res=DictionaryObject(dict(pg['/Resources']))
            del res['/XObject'];pg[N('/Resources')]=res
        layout.append((hits,sha(body)))
        npoints+=nodes
        stream=DecodedStreamObject();stream.set_data(body)
        pg[N('/Contents')]=stream.flate_encode()
        if '/LastModified' in pg:del pg['/LastModified']
    progress(56,'写入独立的矢量副本')
    w=PdfWriter();w.pdf_header=max('%PDF-1.6',reader.pdf_header)
    for key in ('/PageMode','/PageLayout','/Lang','/Version'):
        if key in reader.root_object:w.root_object[N(key)]=reader.root_object[key].clone(w)
    for pg in pages:
        p=w.add_page(pg)
        if not hasattr(p.raw_get('/Contents'),'idnum'):
            p[N('/Contents')]=w._add_object(p['/Contents'])
    b=io.BytesIO();w.write(b);candidate=b.getvalue()
    # Compare every emitted operator and its numeric tokens after a fresh open.
    check=PdfReader(io.BytesIO(candidate))
    if len(check.pages)!=len(pages):raise Mismatch('输出页数不符')
    for old,new,(hits,sig) in zip(pages,check.pages,layout):
        if old.mediabox!=new.mediabox or old.cropbox!=new.cropbox or sha(get_body(new))!=sig:raise Mismatch('重开后画板或绘图指令不一致')
        if hits and '/XObject' in new['/Resources']:raise Mismatch('有散点未完整处理')
    return candidate,[i for i,_ in layout],npoints

def temporary(folder):
    return tempfile.NamedTemporaryFile(dir=folder,prefix='.vt-',suffix='.part',delete=False)

def destination(src):
    want=src.parent if src.parent.name.lower()=='vectortrim' else src.parent/'VectorTrim'
    for folder in (want,Path.home()/'VectorTrim'):
        if len(str(folder))>200 or not clean(folder):continue
        try:
            folder.mkdir(exist_ok=True)
            if not clean(folder):continue
            folder=folder.resolve()
            return folder,temporary(folder)
        except OSError:pass
    raise Invalid('无法建立可写的副本文件夹。')

def verify_bytes(path,expected,message):
    with path.open('rb') as f:
        if hashlib.file_digest(f,'sha256').hexdigest()!=sha(expected):raise Invalid(message)

def write_checked(fh,content):
    with fh:
        fh.write(content);fh.flush();os.fsync(fh.fileno())
        if os.fstat(fh.fileno()).st_size!=len(content):raise Invalid('导出写入不完整。')
    verify_bytes(Path(fh.name),content,'写入校验失败。')

def save_unique(tmp,base,suffix,*,source,limit=10000):
    # Create a new file atomically. Neither operation can overwrite a concurrent save.
    for n in range(1,limit):
        dest=tmp.with_name(base+('' if n==1 else f'-{n}')+suffix)
        if dest==source or not clean(dest):continue
        try:
            if os.name=='nt':os.rename(tmp,dest)
            else:os.link(tmp,dest)
            return dest
        except (FileExistsError,IsADirectoryError):continue
    raise Invalid('同名副本过多，未覆盖任何文件。')

def save_outputs(src,original,outputs,*,pdf_mode=None):
    """Verify the entire set and recheck the source before publishing any file."""
    staged=[];total=0
    try:
        for suffix,data in outputs:
            total+=len(data)
            if not data:raise Invalid('输出内容为空。')
            if not pdf_mode and total>MAXFILE:raise Invalid('导出总量超过 384 MB，请拆分文件。')
            if not staged:folder,fh=destination(src)
            else:fh=temporary(folder)
            staged.append((Path(fh.name),suffix))
            write_checked(fh,data)
        if not staged:raise Invalid('没有可保存的文件。')
        verify_bytes(src,original,'原文件正在被其他程序改动，请稍后重试。')
        if pdf_mode:
            base=src.stem[:min(135,max(10,(235-len(str(folder)))//2))].rstrip('. ') or 'Artwork'
        else:
            base=src.stem[:min(116,max(8,(225-len(str(folder)))//2))].rstrip('. ') or 'Figure'
        base+='-VT-copy' if pdf_mode=='copy' else '-VT'
        return [save_unique(tmp,base,tag,source=src) for tmp,tag in staged],total
    finally:
        for tmp,_ in staged:tmp.unlink(missing_ok=True)

def publish(src,data,content,mode):
    if src.suffix.lower()!='.pdf':raise Invalid('输出文件名无效。')
    paths,_=save_outputs(src,data,[('.pdf',content)],pdf_mode=mode)
    return paths[0]

def process(path,progress=lambda n,msg:None,parallel=True,*,prepare=False):
    given=Path(path).expanduser()
    if given.suffix.lower()!='.pdf' or not given.is_file():raise Invalid('请拖入本机的 PDF 文件。')
    src=given.resolve(strict=True)
    if src.suffix.lower()!='.pdf' or src.stat().st_size>MAXFILE:raise Invalid('请选择 384 MB 以内的 PDF。')
    progress(6,'读取原稿，只读模式')
    data=src.read_bytes()
    if not data.startswith(b'%PDF-') or len(data)>MAXFILE:raise Invalid('文件不是有效的普通 PDF。')
    r=PdfReader(io.BytesIO(data))
    pages,keep=inspect(r)
    detail='';mode='copy';content=data;hits=nodes=0;mean=0.
    future=None;signals=Signals();resources=ResourcePass();before=None
    with concurrent.futures.ThreadPoolExecutor(max_workers=1) as executor:
        if parallel:future=executor.submit(external_proof,data)
        try:
            if keep:raise Keep('文档带有图层、私有数据或特殊页面设置，已保留原结构。')
            candidate,deltas,npoints=rebuild(r,pages,data,progress,signals,resources)
            count=sum(deltas)
            if len(candidate)>=len(data) and not count:raise Keep('重新压缩后文件没有变小，保留原结构。')
            progress(69,'重开副本，核对文字、对象数量和画面')
            after=proof(candidate)
            before=future.result() if future else proof(data,True)
            mean=compare(before,after,deltas)
            content=candidate;hits=count;nodes=npoints
            mode='vector' if hits else 'compressed'
            detail=(f'已合并 {hits:,} 组填充与描边，保留 {nodes:,} 个轮廓锚点' if hits else '已压缩页面数据，保留原有路径和锚点。')
        except Keep as why:
            detail=str(why) or '此文件已较紧凑或包含复杂结构，副本与原文件一致。'
        except Mismatch as exc:
            detail=str(exc)+'，已改用原样副本'
        except (Invalid,subprocess.TimeoutExpired):raise
        except Exception as exc:
            detail='无法安全改写此结构，已取原样副本 ('+type(exc).__name__+')'
        if before is None:before=future.result() if future else proof(data,True)
    if prepare:return src,data,content
    progress(90,'校验源文件，保存到新文件名')
    out=publish(src,data,content,mode)
    kind=classify([m[6] for m in before[0]])
    info=(resources.dropped,resources.reused) if mode!='copy' else (0,0)
    if any(info) and not hits:
        detail=f'清理 {info[0]} 个未使用的资源引用，复用 {info[1]} 个相同图像资源。'
    return Result(out,mode,len(data),len(content),hits,nodes,len(pages),mean,detail,
                  signals.hint(before[0],mode),kind,sha(data)+' '+sha(content),info)
